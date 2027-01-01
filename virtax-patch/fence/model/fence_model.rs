//! Every order of events of a three-node cluster in which one node loses its disk.
//!
//! What decides here is the real code: openraft's own engine (votes, elections, appends, commits), and `fence.rs`
//! of our change to Virtax. What this file adds is the world around them: disks, messages that arrive late, in any
//! order or never, crashes, starts, and one lost disk. It walks every state the limits allow and looks at each one:
//!
//! - A leader has to hold all that was ever confirmed, and no two nodes may confirm different entries at one place.
//! - From each state looked at, with no more mishaps, the cluster has to come to one leader and three full members.
//!
//! What `fencing.rs` does with a decision (write the vote, then the mark, then open) is written again here, in the
//! same order, with a power cut between any two of its writes.
//!
//! Beside the full walk there is one by chance, `random_walk`: many long runs, with more mishaps than the full walk can
//! bear.
//!
//! Not in it: snapshots and purges, time (a leader's lease has always run out, so more elections are possible than in
//! the real program), a change of members, a write that is in memory and not on the disk yet, and the code that sends
//! the messages.

use std::collections::BTreeMap;
use std::collections::HashMap;
use std::collections::hash_map::DefaultHasher;
use std::hash::Hash;
use std::hash::Hasher;
use std::sync::Arc;
use std::sync::Mutex;
use std::sync::atomic::AtomicBool;
use std::sync::atomic::AtomicU64;
use std::sync::atomic::AtomicUsize;
use std::sync::atomic::Ordering;
use std::time::Duration;

use maplit::btreeset;

use crate::Membership;
use crate::MembershipState;
use crate::engine::Command;
use crate::engine::Engine;
use crate::engine::EngineConfig;
use crate::engine::LogIdList;
use crate::engine::testing::UTConfig;
use crate::entry::RaftEntry;
use crate::errors::RejectAppendEntries;
use crate::impls::EntryPayload;
use crate::progress::inflight::Inflight;
use crate::progress::inflight_id::InflightId;
use crate::progress::stream_id::StreamId;
use crate::raft::LogSegment;
use crate::raft::VoteRequest;
use crate::raft::VoteResponse;
use crate::raft_state::IOId;
use crate::raft_state::IOState;
use crate::raft_state::RaftState;
use crate::raft_state::io_state::log_io_id::LogIOId;
use crate::replication::Progress;
use crate::replication::response::ReplicationResult;
use crate::type_config::TypeConfigExt;
use crate::type_config::alias::EntryOf;
use crate::type_config::alias::LogIdOf;
use crate::type_config::alias::StoredMembershipOf;
use crate::type_config::alias::VoteOf;
use crate::utime::Leased;
use crate::vote::RaftLeaderId;
use crate::vote::raft_vote::RaftVote;
use crate::vote::raft_vote::RaftVoteExt;

pub(crate) type Types = UTConfig;

#[path = "fence.rs"]
mod fence;

use fence::Mark;
use fence::Next;
use fence::Stood;

type Log = LogIdOf<Types>;
type Vote = VoteOf<Types>;

/// A mistake put in on purpose. The walk has to find each one.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Mistake {
    None,
    /// The released build: an emptied node takes part at once.
    NoFence,
    /// It takes a leader's changes before the others have answered.
    HearsWhileAsking,
    /// It follows, but does not take the others' highest vote as its own.
    ForgetsTheFloor,
    /// It votes as soon as the others have answered, before it has caught up.
    VotesWhileFollowing,
    /// One answer is enough for it.
    AsksOnlyOne,
    /// The mark is in memory only: a restart lifts the fence.
    MarkNotKept,
    /// It catches up to the one that is less far.
    LeastNotMost,
    /// Each node founds the cluster at once, without saying first that it is ready.
    FoundsUnready,
    /// It says that it is ready, and does not take the others' highest vote as its own first. So did our eighth version.
    ReadyForgetsTheFloor,
    /// An empty keep does not get its first entry, with who the control nodes are, before all else.
    NoFirstEntry,
    /// It asks once how far the others are, and waits for that for ever.
    AsksOnce,
    /// A log with entries of a leader and no mark counts as a full one.
    TrustsItsLog,
    /// The same, for one that was asking before the released build ran there.
    AskingTrustsItsLog,
    /// A kept vote and no mark counts as a full node, whatever its log holds.
    TrustsItsVote,
    /// A first entry of its own, from the released build, stays.
    KeepsItsFirst,
    /// It keeps the mark first, and only then takes the others' highest vote.
    MarkBeforeFloor,
}

#[derive(Debug, Clone, Copy)]
struct Limits {
    terms: u64,
    writes: u8,
    crashes: u8,
    losses: u8,
    drops: u8,
    /// Whether all three start with empty disks, or as a cluster that has run.
    new: bool,
    /// With `new`: the released build has started on each and gone no further, so each has a first entry of its own.
    own: bool,
    /// The cluster runs the released build. Each node gets the build with the fence once, when its time comes.
    upgrade: bool,
    /// A node that lost its disk may have run the released build on the empty one since, and hold a part of the log.
    part: bool,
}

#[derive(Debug, Clone, Default)]
struct Disk {
    vote: Option<Vote>,
    log: Vec<(Log, bool)>,
    mark: Option<Mark>,
    /// Whether the entry with the members is applied: known as confirmed, and in the state the node keeps.
    applied: bool,
}

struct Running {
    eng: Engine<Types>,
    mark: Mark,
    /// It is the released build: it takes part in full, and keeps no mark.
    released: bool,
    answers: BTreeMap<u64, Stood>,
}

impl Clone for Running {
    fn clone(&self) -> Self {
        let mut eng = Engine::new((*self.eng.state).clone(), self.eng.config.clone());
        eng.seen_greater_log = self.eng.seen_greater_log;
        eng.leader = self.eng.leader.clone();
        eng.candidate = self.eng.candidate.clone();
        Self {
            eng,
            mark: self.mark,
            released: self.released,
            answers: self.answers.clone(),
        }
    }
}

#[derive(Clone, Default)]
struct Node {
    disk: Disk,
    run: Option<Running>,
}

#[derive(Debug, Clone, PartialEq)]
enum Message {
    Vote { from: u64, to: u64, req: VoteRequest<Types> },
    Voted { from: u64, to: u64, asked: Vote, resp: VoteResponse<Types> },
    Append {
        from: u64,
        to: u64,
        vote: Vote,
        prev: Option<Log>,
        entries: Vec<(Log, bool)>,
        commit: Option<Log>,
        stream: StreamId,
        inflight: InflightId,
    },
    Appended {
        from: u64,
        to: u64,
        vote: Vote,
        stream: StreamId,
        inflight: InflightId,
        /// None: the call failed, or was refused.
        result: Option<Result<Option<Log>, Result<Log, Vote>>>,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Event {
    Start(u64),
    /// The released build starts on this folder, as it is.
    Back(u64),
    Crash(u64),
    Lose(u64),
    /// Its disk is lost, or it asked and was stopped. The released build then ran there, and kept the vote of `of` and
    /// the first `held` of its entries.
    Part { id: u64, of: u64, held: usize },
    /// The released build stops here. The build with the fence starts next.
    Upgrade(u64),
    Elect(u64),
    Write(u64),
    Beat(u64, u64),
    Deliver(usize),
    Drop(usize),
    Answer { of: u64, to: u64 },
    Decide(u64),
    Reach(u64),
}

#[derive(Clone)]
struct World {
    nodes: [Node; 3],
    messages: Vec<Message>,
    /// What has been confirmed to a caller.
    confirmed: Vec<Log>,
    writes: u8,
    crashes: u8,
    losses: u8,
    drops: u8,
    backs: u8,
    /// Nodes that lost their disk and do not take part again yet.
    lost: u8,
}

fn first(number: u64) -> Log {
    Log::new(crate::type_config::alias::CommittedLeaderIdOf::<Types>::new(0, number), 0)
}

fn members() -> Membership<u64, ()> {
    Membership::new_with_defaults(vec![btreeset! {1, 2, 3}], [])
}

fn entry(at: Log, member: bool) -> EntryOf<Types> {
    let payload = match member {
        true => EntryPayload::Membership(members()),
        false => EntryPayload::Blank,
    };
    EntryOf::<Types>::new(at, payload)
}

impl Disk {
    fn last(&self) -> Option<Log> {
        self.log.last().map(|(at, _)| *at)
    }

    fn start(&self, id: u64) -> Engine<Types> {
        let mut state = RaftState::<Types>::new(id);
        let vote = self.vote.unwrap_or(*state.vote_ref());
        state.vote = Leased::new(Types::now(), Duration::default(), vote);
        state.log_ids = LogIdList::new(None, self.log.iter().map(|(at, _)| *at).fold(vec![], keys));
        if let Some((at, _)) = self.log.iter().rev().find(|(_, member)| *member) {
            let stored = Arc::new(StoredMembershipOf::<Types>::new(Some(*at), members()));
            // As openraft reads it: what is only in the log can still be taken back.
            let applied = if self.applied { stored.clone() } else { Arc::default() };
            state.membership_state = MembershipState::new(applied, stored);
        }
        state.io_state = validit::Valid::new(IOState::new(&id.to_string(), &vote, None, None, None));
        let mut config = EngineConfig::new_default(id);
        config.allow_log_reversion = true;
        config.timer_config.leader_lease = Duration::ZERO;
        let mut eng = Engine::new(state, config);
        eng.startup();
        eng
    }
}

/// The first log id of each leader, and the last one: what a log id list holds.
fn keys(mut list: Vec<Log>, at: Log) -> Vec<Log> {
    let n = list.len();
    if n >= 2 && list[n - 1].leader_id == at.leader_id && list[n - 2].leader_id == at.leader_id {
        list[n - 1] = at;
    } else {
        list.push(at);
    }
    list
}

/// What a world is told apart by, in bytes.
#[derive(Default)]
struct Seal(Vec<u8>);

impl Seal {
    fn put(&mut self, bytes: &[u8]) {
        self.0.push(bytes.len() as u8);
        self.0.extend_from_slice(bytes);
    }

    fn number(&mut self, number: u64) {
        self.0.extend_from_slice(&number.to_le_bytes());
    }

    fn log(&mut self, at: &Option<Log>) {
        match at {
            None => self.0.push(0),
            Some(at) => {
                let (term, node, index) = (at.leader_id.term, at.leader_id.node_id, at.index);
                self.0.extend_from_slice(&[1, term as u8, node as u8, index as u8]);
            }
        }
    }

    fn logs(&mut self, logs: &[Log]) {
        self.number(logs.len() as u64);
        for log in logs {
            self.log(&Some(*log));
        }
    }

    fn vote(&mut self, vote: Option<&Vote>) {
        match vote {
            None => self.0.push(0),
            Some(vote) => {
                let (term, node) = (vote.leader_id.term, vote.leader_id.node_id);
                self.0.extend_from_slice(&[1, term as u8, node as u8, u8::from(vote.committed)]);
            }
        }
    }

    fn mark(&mut self, mark: Option<&Mark>) {
        match mark {
            None => self.0.push(0),
            Some(Mark::Asking) => self.0.push(1),
            Some(Mark::Ready) => self.0.push(2),
            Some(Mark::Open) => self.0.push(3),
            Some(Mark::Following { until, unsure }) => {
                self.0.push(4 + u8::from(*unsure));
                self.log(until);
            }
            Some(Mark::Unsure) => self.0.push(6),
        }
    }

    fn sealed(&self) -> u128 {
        let (mut low, mut high) = (DefaultHasher::new(), DefaultHasher::new());
        self.0.hash(&mut low);
        (1u8, &self.0).hash(&mut high);
        (u128::from(high.finish()) << 64) | u128::from(low.finish())
    }
}

struct Broken(String);

type Step = Result<World, Broken>;

impl World {
    fn begin(limits: Limits, mistake: Mistake) -> World {
        let mut world = World {
            nodes: Default::default(),
            messages: vec![],
            confirmed: vec![],
            writes: 0,
            crashes: 0,
            losses: 0,
            drops: 0,
            backs: 0,
            lost: 0,
        };
        if limits.new {
            if limits.own {
                for (node, id) in world.nodes.iter_mut().zip(1..) {
                    node.disk.log.push((first(id), true));
                }
            }
            if limits.upgrade {
                for id in 1..=3 { world.back(id); world.drain(id, None).ok().expect("it starts"); world.tidy(); }
            }
            return world;
        }
        // A cluster as the released build founds it, run until all is quiet.
        if !limits.upgrade {
            for node in &mut world.nodes {
                node.disk.mark = Some(Mark::Open);
            }
        }
        for id in 1..=3 {
            world = world.after(Event::Start(id), None, Mistake::NoFence).ok().expect("it starts").0;
            world.node(id).run.as_mut().expect("it runs").released = limits.upgrade;
        }
        for _ in 0..200 {
            if world.messages.is_empty() {
                break;
            }
            world = world.after(Event::Deliver(0), None, mistake).ok().expect("the cluster forms").0;
        }
        assert!(world.messages.is_empty() && world.confirmed.len() >= 2, "a leader, and its first entry");
        world
    }

    fn node(&mut self, id: u64) -> &mut Node {
        &mut self.nodes[id as usize - 1]
    }

    fn run(&self, id: u64) -> Option<&Running> {
        self.nodes[id as usize - 1].run.as_ref()
    }

    fn start(&mut self, id: u64, mistake: Mistake) {
        let node = self.node(id);
        let empty = node.disk.vote.is_none() && node.disk.log.is_empty();
        let kept = node.disk.mark;
        let mark = match mistake {
            Mistake::NoFence => Mark::Open,
            Mistake::MarkNotKept if !empty => Mark::Open,
            Mistake::TrustsItsLog if kept.is_none() && fence::led(node.disk.last()) => Mark::Open,
            Mistake::AskingTrustsItsLog if kept == Some(Mark::Asking) && fence::led(node.disk.last()) => Mark::Open,
            Mistake::TrustsItsVote if kept.is_none() && node.disk.vote.is_some() => Mark::Open,
            _ => Mark::at_start(kept, fence::led(node.disk.last())),
        };
        if kept != Some(mark) && (kept.is_some() || !mark.stands()) {
            node.disk.mark = Some(mark);
        }
        let other = match mistake {
            Mistake::NoFirstEntry | Mistake::NoFence => false,
            Mistake::KeepsItsFirst => node.disk.log.is_empty(),
            _ => !fence::led(node.disk.last()),
        };
        if other {
            // The same for all: they are told of the same control nodes.
            node.disk.log = vec![(first(env("MODEL_TOLD", 0)), true)];
        }
        node.run = Some(Running {
            eng: node.disk.start(id),
            mark,
            released: false,
            answers: BTreeMap::new(),
        });
        // As the program does at each start of a node that takes part.
        if mark.stands() {
            let run = self.node(id).run.as_mut().expect("it runs");
            if run.eng.initialize(members()).is_ok() {
                run.eng.elect();
            }
        }
    }

    /// The released build starts on the disk of node `id`, as it is.
    fn back(&mut self, id: u64) {
        let node = self.node(id);
        node.run = Some(Running { eng: node.disk.start(id), mark: Mark::Open, released: true, answers: BTreeMap::new() });
        let run = self.node(id).run.as_mut().expect("it runs");
        if run.eng.initialize(members()).is_ok() {
            run.eng.elect();
        }
    }

    fn found(&mut self, id: u64) {
        let run = self.node(id).run.as_mut().expect("it runs");
        let may = run.eng.state.membership_state.is_campaigner_in_effective_or_committed(&id);
        if may && run.eng.state.vote_ref().leader_id().term == 0 {
            run.eng.elect();
        }
    }

    fn stood(&self, id: u64) -> Stood {
        let run = self.run(id).expect("it runs");
        Stood {
            mark: if run.released { Mark::Unsure } else { run.mark },
            vote: *run.eng.state.vote_ref(),
            last: run.eng.state.log_ids.last().copied(),
        }
    }

    /// Does what node `id`'s engine asked for, as the program does, in order: at most `cut` writes, then the node
    /// dies. Returns how many writes there were.
    fn drain(&mut self, id: u64, cut: Option<usize>) -> Result<usize, Broken> {
        let mut writes = 0;
        loop {
            let node = &mut self.nodes[id as usize - 1];
            let Some(run) = node.run.as_mut() else {
                return Ok(writes);
            };
            if run.eng.leader.is_some() {
                run.eng.replication_handler().initiate_replication();
            }
            let Some(command) = run.eng.output.pop_command() else {
                break;
            };
            let writes_disk = matches!(
                command,
                Command::SaveVote { .. } | Command::AppendEntries { .. } | Command::TruncateLog { .. }
            );
            if writes_disk {
                if cut == Some(writes) {
                    self.dies(id);
                    return Ok(writes);
                }
                writes += 1;
            }
            match command {
                Command::SaveVote { vote } => {
                    node.disk.vote = Some(vote);
                    let io = IOId::<Types>::new(&vote);
                    run.eng.state.log_progress_mut().submit(io.clone());
                    run.eng.state.log_progress_mut().try_flush(io);
                    if !vote.is_committed() && run.eng.candidate_ref().is_some_and(|c| *c.vote_ref() == vote) {
                        run.eng.handle_vote_resp(id, VoteResponse::new(vote, None, true));
                    }
                }
                Command::AppendEntries {
                    committed_vote,
                    entries,
                } => {
                    for entry in entries.as_ref() {
                        let member = matches!(entry.payload, EntryPayload::Membership(_));
                        let at = entry.log_id();
                        let next = node.disk.log.len() as u64;
                        if at.index != next {
                            return Err(Broken(format!("node {id} writes entry {at} after {next} entries")));
                        }
                        node.disk.log.push((at, member));
                    }
                    let last = node.disk.last();
                    let io = IOId::<Types>::new_log_io(committed_vote.clone(), last);
                    run.eng.state.log_progress_mut().submit(io.clone());
                    run.eng.state.log_progress_mut().try_flush(io);
                    let leads = run.eng.leader.as_ref().is_some_and(|leader| leader.committed_vote == committed_vote);
                    if leads {
                        run.eng.replication_handler().update_local_progress(last);
                    }
                }
                Command::UpdateIOProgress { io_id, .. } => {
                    run.eng.state.log_progress_mut().submit(io_id.clone());
                    run.eng.state.log_progress_mut().try_flush(io_id);
                }
                Command::TruncateLog { after } => {
                    let keep = after.map_or(0, |at| at.index + 1);
                    node.disk.log.truncate(keep as usize);
                }
                Command::SendVote { vote_req } => {
                    for to in (1..=3).filter(|to| *to != id) {
                        self.messages.push(Message::Vote {
                            from: id,
                            to,
                            req: vote_req.clone(),
                        });
                    }
                }
                Command::ReplicateSnapshot { .. } | Command::PurgeLog { .. } => {
                    return Err(Broken("a snapshot: not in this model".to_owned()));
                }
                _ => {}
            }
        }
        let node = self.node(id);
        if node.run.as_ref().is_some_and(|run| run.eng.state.local_committed().is_some()) {
            node.disk.applied = true;
        }
        self.sends(id);
        self.leads(id)?;
        Ok(writes)
    }

    fn dies(&mut self, id: u64) {
        self.node(id).run = None;
        // Nor does an answer to its call for votes come to the program that starts after it.
        for message in &mut self.messages {
            if let Message::Vote { from, .. } = message
                && *from == id
            {
                *from = 0;
            }
        }
        // Answers to calls of a program that is gone go nowhere.
        self.messages.retain(|message| match message {
            Message::Voted { to, .. } | Message::Appended { to, .. } => *to != id,
            _ => true,
        });
    }

    /// What a leader has to send and is not waiting for, as the program's sending tasks do.
    fn sends(&mut self, id: u64) {
        let node = &self.nodes[id as usize - 1];
        let Some(leader) = node.run.as_ref().and_then(|run| run.eng.leader.as_deref()) else {
            return;
        };
        let vote: Vote = leader.committed_vote.clone().into_vote();
        let commit = node.run.as_ref().and_then(|run| run.eng.state.cluster_committed().copied());
        let mut new = vec![];
        for item in leader.progress.iter().filter(|item| item.id != id) {
            let (range, number) = match &item.data.inflight {
                Inflight::Probe {
                    log_id_range,
                    inflight_id,
                } => (
                    (log_id_range.prev, log_id_range.last.map(|at| at.index)),
                    *inflight_id,
                ),
                Inflight::LogsSince { prev, inflight_id } => {
                    ((*prev, node.disk.last().map(|at| at.index)), *inflight_id)
                }
                _ => continue,
            };
            let under_way = self.messages.iter().any(|message| match message {
                Message::Append {
                    from,
                    to,
                    vote: of,
                    inflight,
                    stream,
                    ..
                } => *from == id && *to == item.id && *of == vote && *inflight == number && *stream == item.data.stream_id,
                Message::Appended {
                    from,
                    to,
                    vote: of,
                    inflight,
                    stream,
                    ..
                } => *from == item.id && *to == id && *of == vote && *inflight == number && *stream == item.data.stream_id,
                _ => false,
            });
            let (prev, upto) = range;
            let first = prev.map_or(0, |at| at.index + 1) as usize;
            let end = upto.map_or(0, |index| index + 1) as usize;
            if under_way || first >= end {
                continue;
            }
            new.push(Message::Append {
                from: id,
                to: item.id,
                vote,
                prev,
                entries: node.disk.log[first..end].to_vec(),
                commit,
                stream: item.data.stream_id,
                inflight: number,
            });
        }
        self.messages.extend(new);
    }

    /// Looks at node `id` as a leader: it has to hold all that was confirmed, and confirms more.
    fn leads(&mut self, id: u64) -> Result<(), Broken> {
        let node = &self.nodes[id as usize - 1];
        let Some(run) = node.run.as_ref() else {
            return Ok(());
        };
        let Some(leader) = run.eng.leader.as_deref() else {
            return Ok(());
        };
        let holds: Vec<Log> = node.disk.log.iter().map(|(at, _)| *at).collect();
        let vote: Vote = leader.committed_vote.clone().into_vote();
        // An old leader that does not know of a later one yet lacks what that one confirmed. It may not confirm
        // anything else, and that is looked at below.
        let latest = self.confirmed.last().is_none_or(|at| *vote.leader_id() >= at.leader_id);
        if latest && let Some((index, lost)) = self.confirmed.iter().enumerate().find(|(n, at)| holds.get(*n) != Some(at))
        {
            return Err(Broken(format!(
                "LOST: node {id} leads at {vote} and lacks the confirmed entry {index} ({lost})"
            )));
        }
        let Some(committed) = run.eng.state.cluster_committed() else {
            return Ok(());
        };
        for (index, at) in holds.iter().enumerate().take(committed.index as usize + 1) {
            match self.confirmed.get(index) {
                Some(known) if known == at => {}
                Some(known) => {
                    return Err(Broken(format!(
                        "TWICE: node {id} confirms {at} as entry {index}, and {known} was confirmed there"
                    )));
                }
                None => self.confirmed.push(*at),
            }
        }
        Ok(())
    }

    /// The world after `event`. With `cut` the node that acts dies after that many writes.
    fn after(&self, event: Event, cut: Option<usize>, mistake: Mistake) -> Result<(World, usize), Broken> {
        let mut world = self.clone();
        let actor;
        match event {
            Event::Start(id) => {
                actor = id;
                world.start(id, mistake);
            }
            Event::Back(id) => {
                actor = id;
                world.backs += 1;
                world.back(id);
            }
            Event::Crash(id) => {
                world.crashes += 1;
                world.dies(id);
                return Ok((world, 0));
            }
            Event::Lose(id) => {
                world.losses += 1;
                world.lost |= 1 << id;
                world.node(id).disk = Disk::default();
                return Ok((world, 0));
            }
            Event::Part { id, of, held } => {
                let mark = world.node(id).disk.mark.filter(|mark| *mark == Mark::Asking);
                world.losses += u8::from(mark.is_none());
                world.lost |= 1 << id;
                let other = &world.nodes[of as usize - 1].disk;
                let (vote, log) = (other.vote, other.log[..held].to_vec());
                world.node(id).disk = Disk {
                    vote,
                    log,
                    mark,
                    ..Disk::default()
                };
                return Ok((world, 0));
            }
            Event::Upgrade(id) => {
                world.dies(id);
                return Ok((world, 0));
            }
            Event::Elect(id) => {
                actor = id;
                world.node(id).run.as_mut().expect("it runs").eng.elect();
            }
            Event::Write(id) => {
                actor = id;
                world.writes += 1;
                let eng = &mut world.node(id).run.as_mut().expect("it runs").eng;
                let Ok(mut leader) = eng.try_leader_handler() else {
                    unreachable!("it leads")
                };
                leader.leader_append_entries([EntryPayload::Normal(0)]);
            }
            Event::Beat(from, to) => {
                actor = to;
                return world.beat(from, to, actor, cut);
            }
            Event::Drop(at) => {
                world.drops += 1;
                let Message::Append {
                    from,
                    to,
                    vote,
                    stream,
                    inflight,
                    ..
                } = world.messages.remove(at)
                else {
                    unreachable!("only these are dropped")
                };
                world.messages.push(Message::Appended {
                    from: to,
                    to: from,
                    vote,
                    stream,
                    inflight,
                    result: None,
                });
                return Ok((world, 0));
            }
            Event::Deliver(at) => {
                let message = world.messages.remove(at);
                return world.deliver(message, cut, mistake);
            }
            Event::Answer { of, to } => {
                let stood = world.stood(of);
                world.node(to).run.as_mut().expect("it runs").answers.insert(of, stood);
                return Ok((world, 0));
            }
            Event::Decide(id) => return world.decide(id, cut, mistake),
            Event::Reach(id) => {
                world.lost &= !(1 << id);
                let node = world.node(id);
                node.disk.mark = Some(Mark::Open);
                let run = node.run.as_mut().expect("it runs");
                run.mark = Mark::Open;
                run.answers.clear();
                return Ok((world, 1));
            }
        }
        let writes = world.drain(actor, cut)?;
        Ok((world, writes))
    }

    /// A heartbeat, there and back at once.
    fn beat(mut self, from: u64, to: u64, actor: u64, cut: Option<usize>) -> Result<(World, usize), Broken> {
        let (vote, matching, stream): (Vote, _, _) = {
            let leader = self.run(from).and_then(|run| run.eng.leader.as_deref()).expect("it leads");
            let item = leader.progress.try_get(&to).expect("a member");
            (leader.committed_vote.clone().into_vote(), item.matching, item.data.stream_id)
        };
        let result = {
            let eng = &mut self.node(to).run.as_mut().expect("it runs").eng;
            eng.append_entries(&vote, LogSegment::new(matching, vec![]))
        };
        let writes = self.drain(to, cut)?;
        let _ = actor;
        if self.run(to).is_none() {
            return Ok((self, writes));
        }
        let eng = &mut self.node(from).run.as_mut().expect("it runs").eng;
        match result {
            Ok(_) => {}
            Err(RejectAppendEntries::RejectVote(reject)) => {
                eng.vote_handler().update_vote(&reject.higher).ok();
            }
            Err(_) => {
                if let Some(mut rh) = eng.try_replication_handler() {
                    rh.update_progress(
                        stream,
                        Progress {
                            target: to,
                            result: Ok(ReplicationResult(Err(matching.expect("none never conflicts")))),
                            hint: None,
                        },
                        None,
                    );
                }
            }
        }
        self.drain(from, None)?;
        Ok((self, writes))
    }

    fn deliver(mut self, message: Message, cut: Option<usize>, mistake: Mistake) -> Result<(World, usize), Broken> {
        match message {
            Message::Vote { from, to, req } => {
                let Some(run) = self.node(to).run.as_mut() else {
                    return Ok((self, 0));
                };
                let following = matches!(run.mark, Mark::Following { .. });
                if !(run.mark.votes_for(req.last_log_id) || mistake == Mistake::VotesWhileFollowing && following) {
                    return Ok((self, 0));
                }
                let asked = req.vote;
                let resp = run.eng.handle_vote_req(req);
                let writes = self.drain(to, cut)?;
                if self.run(to).is_some() && from != 0 && self.run(from).is_some() {
                    self.messages.push(Message::Voted {
                        from: to,
                        to: from,
                        asked,
                        resp,
                    });
                }
                Ok((self, writes))
            }
            Message::Voted { from, to, asked, resp } => {
                let Some(run) = self.node(to).run.as_mut() else {
                    return Ok((self, 0));
                };
                if run.eng.candidate_ref().is_some_and(|candidate| *candidate.vote_ref() == asked) {
                    run.eng.handle_vote_resp(from, resp);
                }
                let writes = self.drain(to, cut)?;
                Ok((self, writes))
            }
            Message::Append {
                from,
                to,
                vote,
                prev,
                entries,
                commit,
                stream,
                inflight,
            } => {
                let mut result = None;
                let mut writes = 0;
                let hears = self.run(to).is_some_and(|run| run.mark.hears() || mistake == Mistake::HearsWhileAsking);
                if hears {
                    let eng = &mut self.node(to).run.as_mut().expect("it runs").eng;
                    let entries = entries.iter().map(|(at, member)| entry(*at, *member)).collect();
                    let answer = eng.append_entries(&vote, LogSegment::new(prev, entries));
                    eng.state.update_committed(LogIOId::new(vote.to_committed(), commit));
                    result = Some(match answer {
                        Ok(last) => Ok(last),
                        Err(RejectAppendEntries::RejectVote(reject)) => Err(Err(reject.higher)),
                        Err(RejectAppendEntries::ConflictingLogId(conflict)) => Err(Ok(conflict.expect)),
                    });
                    writes = self.drain(to, cut)?;
                    if self.run(to).is_none() {
                        result = None;
                    }
                }
                if self.run(from).is_some() {
                    self.messages.push(Message::Appended {
                        from: to,
                        to: from,
                        vote,
                        stream,
                        inflight,
                        result,
                    });
                }
                Ok((self, writes))
            }
            Message::Appended {
                from,
                to,
                vote,
                stream,
                inflight,
                result,
            } => {
                let Some(run) = self.node(to).run.as_mut() else {
                    return Ok((self, 0));
                };
                let leads = run.eng.leader.as_ref().is_some_and(|leader| {
                    let of: Vote = leader.committed_vote.clone().into_vote();
                    of == vote
                });
                if leads {
                    let progress = |result| Progress {
                        target: from,
                        result,
                        hint: None,
                    };
                    let progress = match result {
                        Some(Err(Err(higher))) => {
                            run.eng.vote_handler().update_vote(&higher).ok();
                            None
                        }
                        Some(Ok(last)) => Some(progress(Ok(ReplicationResult(Ok(last))))),
                        Some(Err(Ok(conflict))) => Some(progress(Ok(ReplicationResult(Err(conflict))))),
                        None => Some(progress(Err("the call failed".to_owned()))),
                    };
                    if let Some(progress) = progress
                        && let Some(mut rh) = run.eng.try_replication_handler()
                    {
                        rh.update_progress(stream, progress, Some(inflight));
                    }
                }
                let writes = self.drain(to, cut)?;
                Ok((self, writes))
            }
        }
    }

    /// What `fencing` does once the others have answered, in its order.
    fn decide(mut self, id: u64, cut: Option<usize>, mistake: Mistake) -> Result<(World, usize), Broken> {
        let own = self.stood(id);
        let others: Vec<Stood> = self.run(id).expect("it runs").answers.values().copied().collect();
        let unsure = matches!(own.mark, Mark::Unsure | Mark::Following { unsure: true, .. });
        let mut next = fence::next(id, &own, &others);
        match (mistake, &mut next) {
            (Mistake::LeastNotMost, Next::Follow { until, .. }) => {
                *until = others.iter().map(|other| other.last).min().flatten();
            }
            (Mistake::FoundsUnready, Next::Ready { .. }) => next = Next::Found,
            (Mistake::ReadyForgetsTheFloor, Next::Ready { floor }) => *floor = None,
            _ => {}
        }
        let (floor, mark) = match next {
            Next::Wait => {
                // It asks again those that do not take part, as the program does.
                let run = self.node(id).run.as_mut().expect("it runs");
                run.answers.retain(|_, stood| stood.mark == Mark::Open);
                return Ok((self, 0));
            }
            Next::Ready { floor } => (floor, Mark::Ready),
            Next::Found => (None, Mark::Open),
            Next::Nearer { until } => (None, Mark::Following { until, unsure }),
            Next::Follow { floor, until } => (Some(floor), Mark::Following { until, unsure }),
        };
        let mut writes = 0;
        if mistake == Mistake::MarkBeforeFloor && floor.is_some() {
            if cut == Some(writes) {
                self.dies(id);
                return Ok((self, writes));
            }
            writes += 1;
            self.node(id).disk.mark = Some(mark);
        }
        if let Some(floor) = floor.filter(|_| mistake != Mistake::ForgetsTheFloor)
            && own.vote < floor
        {
            let eng = &mut self.node(id).run.as_mut().expect("it runs").eng;
            let answer = eng.handle_vote_req(VoteRequest::new(floor, own.last));
            writes += self.drain(id, cut.map(|cut| cut - writes))?;
            if self.run(id).is_none() {
                return Ok((self, writes));
            }
            if answer.vote < floor {
                return Err(Broken(format!("STUCK: node {id} cannot take the floor {floor}")));
            }
        }
        if cut == Some(writes) {
            self.dies(id);
            return Ok((self, writes));
        }
        writes += 1;
        let node = self.node(id);
        node.disk.mark = Some(mark);
        let run = node.run.as_mut().expect("it runs");
        run.mark = mark;
        // What it heard goes with its work behind the fence. Until then it keeps what nodes that take part said.
        run.answers.retain(|_, stood| mark != Mark::Open && stood.mark == Mark::Open);
        if cut == Some(writes) {
            self.dies(id);
            return Ok((self, writes));
        }
        if next == Next::Found {
            self.found(id);
            writes += self.drain(id, cut.map(|cut| cut - writes))?;
        }
        Ok((self, writes))
    }

    /// Every event that can come next.
    fn events(&self, limits: Limits, mistake: Mistake) -> Vec<Event> {
        let mut events = vec![];
        for (at, message) in self.messages.iter().enumerate() {
            // One that does nothing now but vanish may as well stay under way: all that can come then, can come.
            if self.does_nothing(message, mistake) {
                continue;
            }
            events.push(Event::Deliver(at));
            if self.drops < limits.drops && matches!(message, Message::Append { .. }) {
                events.push(Event::Drop(at));
            }
        }
        for id in 1..=3u64 {
            let node = &self.nodes[id as usize - 1];
            let Some(run) = &node.run else {
                events.push(Event::Start(id));
                if self.backs < env("MODEL_BACKS", 0) as u8 && self.lost & (1 << id) == 0 {
                    events.push(Event::Back(id));
                }
                let holds = node.disk.vote.is_some() || !node.disk.log.is_empty() || node.disk.mark.is_some();
                let may_lose = self.losses < limits.losses && self.lost == 0;
                if may_lose && holds {
                    events.push(Event::Lose(id));
                }
                let asked = node.disk.mark == Some(Mark::Asking) && !fence::led(node.disk.last());
                if asked || may_lose && holds {
                    for of in (1..=3).filter(|of| limits.part && *of != id) {
                        // It can only have followed a leader, or one that followed it.
                        let other = &self.nodes[of as usize - 1].disk;
                        if other.vote.is_some_and(|vote| vote.is_committed() && vote.leader_id().node_id != id) {
                            events.extend((0..=other.log.len()).map(|held| Event::Part { id, of, held }));
                        }
                    }
                }
                continue;
            };
            if run.released {
                events.push(Event::Upgrade(id));
            } else if self.crashes < limits.crashes {
                events.push(Event::Crash(id));
            }
            let leads = run.eng.leader.is_some();
            let following = matches!(run.mark, Mark::Following { .. });
            let may = run.mark.stands() || mistake == Mistake::VotesWhileFollowing && following;
            if may
                && !leads
                && run.eng.state.vote_ref().leader_id().term < limits.terms
                && run.eng.state.membership_state.is_campaigner_in_effective_or_committed(&id)
            {
                events.push(Event::Elect(id));
            }
            if leads {
                if self.writes < limits.writes {
                    events.push(Event::Write(id));
                }
                for to in (1..=3).filter(|to| *to != id) {
                    let hears = self.run(to).is_some_and(|run| run.mark.hears());
                    if hears {
                        events.push(Event::Beat(id, to));
                    }
                }
            }
            let again = following && mistake != Mistake::AsksOnce && !run.mark.reached(node.disk.last());
            if run.mark.asks() || again {
                for of in (1..=3).filter(|of| *of != id && self.run(*of).is_some()) {
                    if run.answers.get(&of) != Some(&self.stood(of)) {
                        events.push(Event::Answer { of, to: id });
                    }
                }
                let others: Vec<Stood> = run.answers.values().copied().collect();
                // While it follows, only an answer that brings it nearer changes anything.
                let one = mistake == Mistake::AsksOnlyOne && !others.is_empty();
                if (one || run.mark.knows_enough(&others, 2)) && (!again || fence::next(id, &self.stood(id), &others) != Next::Wait) {
                    events.push(Event::Decide(id));
                }
            }
            if run.mark.reached(node.disk.last()) {
                events.push(Event::Reach(id));
            }
        }
        events
    }

    /// Takes away the answers nobody waits for any more: they change nothing, now or later.
    fn tidy(&mut self) {
        let nodes = &self.nodes;
        self.messages.retain(|message| match message {
            // A plain no, with no higher vote, only makes a candidate wait longer.
            Message::Voted { asked, resp, .. } if !resp.vote_granted && resp.vote <= *asked => false,
            Message::Voted { to, asked, .. } => nodes[*to as usize - 1]
                .run
                .as_ref()
                .and_then(|run| run.eng.candidate_ref())
                .is_some_and(|candidate| candidate.vote_ref() == asked),
            Message::Appended { to, vote, .. } => nodes[*to as usize - 1]
                .run
                .as_ref()
                .and_then(|run| run.eng.leader.as_deref())
                .is_some_and(|leader| {
                    let of: Vote = leader.committed_vote.clone().into_vote();
                    of == *vote
                }),
            _ => true,
        });
    }

    /// Whether `message` would be gone without a trace if it came now.
    fn does_nothing(&self, message: &Message, mistake: Mistake) -> bool {
        match message {
            Message::Vote { to, req, .. } => self.run(*to).is_none_or(|run| {
                let following = matches!(run.mark, Mark::Following { .. });
                !(run.mark.votes_for(req.last_log_id) || mistake == Mistake::VotesWhileFollowing && following)
            }),
            Message::Append { from, to, .. } => {
                let hears = self.run(*to).is_some_and(|run| run.mark.hears() || mistake == Mistake::HearsWhileAsking);
                !hears && self.run(*from).is_none()
            }
            _ => false,
        }
    }

    /// The one that leads at the highest vote, unless a node knows of a later one.
    fn leader(&self) -> Option<u64> {
        let high = (1..=3).filter_map(|id| self.run(id)).map(|run| *run.eng.state.vote_ref().leader_id()).max()?;
        (1..=3).find(|id| {
            self.run(*id).and_then(|run| run.eng.leader.as_deref()).is_some_and(|leader| {
                let vote: Vote = leader.committed_vote.clone().into_vote();
                *vote.leader_id() == high
            })
        })
    }

    /// Whether all but `dead` take part, one leads, and all hold what it holds.
    fn settled(&self, dead: Option<u64>) -> bool {
        let Some(leader) = self.leader() else {
            return false;
        };
        let holds = &self.nodes[leader as usize - 1].disk.log;
        (1..=3).filter(|id| Some(*id) != dead).all(|id| {
            self.run(id).is_some_and(|run| run.mark == Mark::Open)
                && self.nodes[id as usize - 1].disk.log == *holds
        }) && self.run(leader).is_some_and(|run| {
            run.eng.state.cluster_committed().copied() == holds.last().map(|(at, _)| *at)
        })
    }

    /// Whether the cluster comes to rest from here: with all up, and also when one node is gone for good and the two
    /// others, one of which takes part, have forgotten nothing. Two that are only ready need the third: nothing was
    /// ever confirmed then, and that is a limit we name. So is an upgrade while one is down.
    fn settles(&self, mistake: Mistake) -> Result<(), Broken> {
        self.rests(mistake, None)?;
        for dead in 1..=3 {
            let mut marks = (1..=3).filter(|id| *id != dead).map(|id| {
                self.run(id).filter(|run| !run.released).map(|run| run.mark)
            });
            let (one, two) = (marks.next().flatten(), marks.next().flatten());
            let whole = |mark| matches!(mark, Some(Mark::Open | Mark::Ready));
            if whole(one) && whole(two) && (one == Some(Mark::Open) || two == Some(Mark::Open)) {
                self.rests(mistake, Some(dead))?;
            }
        }
        Ok(())
    }

    /// Lets the world run on with no more mishaps, and looks whether it comes to rest: all but `dead` up, one leader.
    fn rests(&self, mistake: Mistake, dead: Option<u64>) -> Result<(), Broken> {
        let mut world = self.clone();
        if let Some(dead) = dead {
            world.dies(dead);
        }
        for id in 1..=3 {
            if world.run(id).is_some_and(|run| run.released) {
                world.dies(id);
            }
        }
        let tell = std::env::var("MODEL_TELL").is_ok();
        for round in 0..40u64 {
            if tell && round < 6 {
                println!("round {round}: {}", world.told());
            }
            for id in 1..=3 {
                if world.run(id).is_none() && Some(id) != dead {
                    world = world.after(Event::Start(id), None, mistake)?.0;
                }
            }
            for _ in 0..200 {
                world.tidy();
                // To one that is gone for good nothing comes, and nothing from it.
                world.messages.retain(|message| match message {
                    Message::Vote { from, to, .. }
                    | Message::Voted { from, to, .. }
                    | Message::Append { from, to, .. }
                    | Message::Appended { from, to, .. } => Some(*from) != dead && Some(*to) != dead,
                });
                if world.messages.is_empty() {
                    break;
                }
                let text = world.shown(Event::Deliver(0));
                world = world.after(Event::Deliver(0), None, mistake)?.0;
                if tell && round < 6 {
                    println!("  {text}\n  -> {}", world.told());
                }
            }
            for id in 1..=3 {
                let again = mistake != Mistake::AsksOnce
                    && world.run(id).is_some_and(|run| matches!(run.mark, Mark::Following { .. }));
                if again || world.run(id).is_some_and(|run| run.mark.asks()) {
                    for of in (1..=3).filter(|of| *of != id && Some(*of) != dead) {
                        world = world.after(Event::Answer { of, to: id }, None, mistake)?.0;
                    }
                    let others: Vec<Stood> = world.run(id).map(|run| run.answers.values().copied().collect()).unwrap_or_default();
                    if world.run(id).is_some_and(|run| run.mark.knows_enough(&others, 2)) {
                        world = world.after(Event::Decide(id), None, mistake)?.0;
                    }
                }
                let last = world.nodes[id as usize - 1].disk.last();
                if world.run(id).is_some_and(|run| run.mark.reached(last)) {
                    world = world.after(Event::Reach(id), None, mistake)?.0;
                }
            }
            if world.messages.is_empty() && world.settled(dead) {
                return Ok(());
            }
            match world.leader() {
                Some(leader) => {
                    for to in (1..=3).filter(|to| *to != leader) {
                        let leads = world.leader() == Some(leader);
                        if leads && world.run(to).is_some_and(|run| run.mark.hears()) {
                            world = world.after(Event::Beat(leader, to), None, mistake)?.0;
                        }
                    }
                }
                None if world.messages.is_empty() => {
                    // Twice in a row: after one that was refused for its vote, the next is with a higher one.
                    let id = round / 2 % 3 + 1;
                    let may = world.run(id).is_some_and(|run| {
                        run.mark.stands()
                            && run.eng.leader.is_none()
                            && run.eng.state.membership_state.is_campaigner_in_effective_or_committed(&id)
                    });
                    if may {
                        world = world.after(Event::Elect(id), None, mistake)?.0;
                    }
                }
                None => {}
            }
        }
        let marks: Vec<Option<Mark>> = (1..=3).map(|id| world.run(id).map(|run| run.mark)).collect();
        Err(Broken(format!(
            "STUCK: with all up but {dead:?} and no more mishaps it never comes to one leader and three that take part: {marks:?}, leader {:?}, \
             votes {:?}, logs {:?}, committed {:?}, under way {:?}",
            world.leader(),
            (1..=3).map(|id| world.run(id).map(|run| run.eng.state.vote_ref().to_string())).collect::<Vec<_>>(),
            (1..=3).map(|id: usize| world.nodes[id - 1].disk.log.iter().map(|(at, member)| format!("{at}{}", if *member { "m" } else { "" })).collect::<Vec<_>>()).collect::<Vec<_>>(),
            (1..=3).map(|id| world.run(id).map(|run| run.eng.state.cluster_committed().map(|at| at.to_string()))).collect::<Vec<_>>(),
            world.messages,
        )))
    }

    /// A number for the world, the same for two that cannot be told apart by anything that comes later.
    fn key(&self) -> u128 {
        let mut all = Seal::default();
        all.put(&[self.writes, self.crashes, self.losses, self.drops, self.backs, self.lost]);
        all.logs(&self.confirmed);
        for node in &self.nodes {
            all.vote(node.disk.vote.as_ref());
            all.number(node.disk.log.len() as u64);
            for (log, member) in &node.disk.log {
                all.log(&Some(*log));
                all.put(&[u8::from(*member)]);
            }
            all.mark(node.disk.mark.as_ref());
            all.put(&[u8::from(node.disk.applied)]);
            let Some(run) = &node.run else {
                all.put(b"down");
                continue;
            };
            let eng = &run.eng;
            all.vote(Some(eng.state.vote_ref()));
            all.mark(Some(&run.mark));
            all.put(&[u8::from(run.released)]);
            all.log(&eng.state.cluster_committed().copied());
            let members = &eng.state.membership_state;
            all.log(&members.committed().log_id().clone());
            all.log(&members.effective().log_id().clone());
            for (id, answer) in &run.answers {
                all.number(*id);
                all.mark(Some(&answer.mark));
                all.vote(Some(&answer.vote));
                all.log(&answer.last);
            }
            if let Some(candidate) = eng.candidate_ref() {
                all.put(b"candidate");
                all.vote(Some(candidate.vote_ref()));
                let by: u64 = candidate.granters().map(|id| 1 << id).sum();
                all.number(by);
            }
            if let Some(leader) = eng.leader.as_deref() {
                all.put(b"leader");
                all.vote(Some(&leader.committed_vote.clone().into_vote()));
                all.log(leader.progress.quorum_accepted());
                for id in 1..=3 {
                    let Some(item) = leader.progress.try_get(&id) else {
                        continue;
                    };
                    all.log(&item.matching);
                    all.number(item.data.searching_end);
                    all.number(item.data.probe_start.map_or(0, |at| at + 1));
                    match &item.data.inflight {
                        Inflight::None => all.put(b"-"),
                        Inflight::Probe { log_id_range, .. } => {
                            all.put(b"p");
                            all.log(&log_id_range.prev);
                            all.log(&log_id_range.last);
                        }
                        Inflight::LogsSince { prev, .. } => {
                            all.put(b"s");
                            all.log(prev);
                        }
                        Inflight::Snapshot { .. } => all.put(b"!"),
                    }
                }
            }
        }
        let current = |leader: u64, peer: u64, stream: &StreamId, inflight: &InflightId| {
            self.run(leader).and_then(|run| run.eng.leader.as_deref()).is_some_and(|leader| {
                leader.progress.try_get(&peer).is_some_and(|item| {
                    item.data.stream_id == *stream
                        && match &item.data.inflight {
                            Inflight::Probe { inflight_id, .. } | Inflight::LogsSince { inflight_id, .. } => {
                                inflight_id == inflight
                            }
                            _ => false,
                        }
                })
            })
        };
        // The order of the messages is nothing: each can be the next.
        let mut messages: Vec<u128> = self
            .messages
            .iter()
            .map(|message| {
                let mut one = Seal::default();
                match message {
                    Message::Vote { from, to, req } => {
                        one.put(&[1, *from as u8, *to as u8]);
                        one.vote(Some(&req.vote));
                        one.log(&req.last_log_id);
                    }
                    Message::Voted { from, to, asked, resp } => {
                        one.put(&[2, *from as u8, *to as u8, u8::from(resp.vote_granted)]);
                        one.vote(Some(asked));
                        one.vote(Some(&resp.vote));
                        one.log(&resp.last_log_id);
                    }
                    Message::Append {
                        from,
                        to,
                        vote,
                        prev,
                        entries,
                        commit,
                        stream,
                        inflight,
                    } => {
                        let current = current(*from, *to, stream, inflight);
                        one.put(&[3, *from as u8, *to as u8, entries.len() as u8, u8::from(current)]);
                        one.vote(Some(vote));
                        one.log(prev);
                        one.log(&entries.last().map(|(at, _)| *at));
                        one.log(commit);
                    }
                    Message::Appended {
                        from,
                        to,
                        vote,
                        stream,
                        inflight,
                        result,
                    } => {
                        one.put(&[4, *from as u8, *to as u8, u8::from(current(*to, *from, stream, inflight))]);
                        one.vote(Some(vote));
                        match result {
                            None => one.put(b"failed"),
                            Some(Ok(last)) => {
                                one.put(b"holds");
                                one.log(last);
                            }
                            Some(Err(Ok(conflict))) => {
                                one.put(b"conflict");
                                one.log(&Some(*conflict));
                            }
                            Some(Err(Err(higher))) => {
                                one.put(b"higher");
                                one.vote(Some(higher));
                            }
                        }
                    }
                }
                one.sealed()
            })
            .collect();
        messages.sort_unstable();
        for message in messages {
            all.number(message as u64);
            all.number((message >> 64) as u64);
        }
        all.sealed()
    }

    fn told(&self) -> String {
        let node = |id: u64| {
            let node = &self.nodes[id as usize - 1];
            let log: Vec<String> = node.disk.log.iter().map(|(at, _)| at.to_string()).collect();
            let run = node.run.as_ref().map(|run| {
                let committed = run.eng.state.cluster_committed().map(|at| at.to_string());
                (run.mark, run.eng.state.vote_ref().to_string(), committed)
            });
            format!("{id}: {log:?} {run:?}")
        };
        format!("{} | {} | {}", node(1), node(2), node(3))
    }

    fn shown(&self, event: Event) -> String {
        match event {
            Event::Deliver(at) => format!("arrives: {:?}", self.messages[at]),
            Event::Drop(at) => format!("fails: {:?}", self.messages[at]),
            other => format!("{other:?}"),
        }
    }
}

struct Found {
    states: u64,
    broken: Option<(String, Vec<String>)>,
    whole: bool,
}

/// What is under way: a world, how deep it is, and how it came about.
type Work = (World, u32, Option<Arc<Path>>);

struct Path {
    before: Option<Arc<Path>>,
    event: String,
}

fn told(mut path: Option<Arc<Path>>) -> Vec<String> {
    let mut told = vec![];
    while let Some(step) = path {
        told.push(step.event.clone());
        path = step.before.clone();
    }
    told.reverse();
    told
}

/// Walks every state within `limits`, at most `deep` events from the first and at most `most` states.
fn walk(limits: Limits, mistake: Mistake, deep: u32, most: u64) -> Found {
    const SHARDS: usize = 256;
    let threads: usize = std::env::var("MODEL_THREADS").ok().and_then(|n| n.parse().ok()).unwrap_or(4);
    let seen: Vec<Mutex<HashMap<u128, u32>>> = (0..SHARDS).map(|_| Mutex::default()).collect();
    let queue: Mutex<Vec<Work>> = Mutex::new(vec![(World::begin(limits, mistake), 0, None)]);
    let (states, busy, stop) = (AtomicU64::new(0), AtomicUsize::new(0), AtomicBool::new(false));
    let broken: Mutex<Option<(String, Vec<String>)>> = Mutex::new(None);
    let cut_short = AtomicBool::new(false);
    // Of how many states one is looked at for whether it comes to rest. 0: none.
    let settle = env("MODEL_SETTLE", 1);
    let (began, within) = (std::time::Instant::now(), Duration::from_secs(env("MODEL_SECONDS", 1_000_000)));
    std::thread::scope(|scope| {
        for _ in 0..threads {
            std::thread::Builder::new()
                .stack_size(64 << 20)
                .spawn_scoped(scope, || {
                    let mut own: Vec<Work> = vec![];
                    loop {
                        if stop.load(Ordering::Relaxed) {
                            return;
                        }
                        if own.is_empty() {
                            let mut queue = queue.lock().unwrap();
                            let take = queue.len().min(8);
                            let from = queue.len() - take;
                            own = queue.split_off(from);
                            if own.is_empty() {
                                if busy.load(Ordering::SeqCst) == 0 {
                                    return;
                                }
                                drop(queue);
                                std::thread::sleep(Duration::from_millis(1));
                                continue;
                            }
                            busy.fetch_add(1, Ordering::SeqCst);
                        }
                        while let Some((world, depth, path)) = own.pop() {
                            if stop.load(Ordering::Relaxed) {
                                break;
                            }
                            let key = world.key();
                            {
                                let mut seen = seen[key as usize % SHARDS].lock().unwrap();
                                match seen.get_mut(&key) {
                                    Some(before) if deep == u32::MAX || *before <= depth => continue,
                                    Some(before) => *before = depth,
                                    None => {
                                        seen.insert(key, depth);
                                        if states.fetch_add(1, Ordering::Relaxed) >= most || began.elapsed() > within {
                                            cut_short.store(true, Ordering::Relaxed);
                                            stop.store(true, Ordering::Relaxed);
                                        }
                                    }
                                }
                            }
                            if depth >= deep {
                                cut_short.store(true, Ordering::Relaxed);
                                continue;
                            }
                            if settle > 0
                                && key as u64 % settle == 0
                                && let Err(Broken(why)) = world.settles(mistake)
                            {
                                let mut broken = broken.lock().unwrap();
                                if broken.is_none() {
                                    *broken = Some((why, told(path.clone())));
                                }
                                unsafe { std::env::set_var("MODEL_TELL", "1") };
                                world.settles(mistake).ok();
                                stop.store(true, Ordering::Relaxed);
                                break;
                            }
                            for event in world.events(limits, mistake) {
                                let step = |more: &str| {
                                    Some(Arc::new(Path {
                                        before: path.clone(),
                                        event: format!("{}{more}", world.shown(event)),
                                    }))
                                };
                                let mut took = |next: Step, more: &str| match next {
                                    Ok(mut next) => {
                                        next.tidy();
                                        own.push((next, depth + 1, step(more)));
                                    }
                                    Err(Broken(why)) => {
                                        let mut broken = broken.lock().unwrap();
                                        if broken.is_none() {
                                            *broken = Some((why, told(step(more))));
                                        }
                                        stop.store(true, Ordering::Relaxed);
                                    }
                                };
                                match world.after(event, None, mistake) {
                                    Err(why) => took(Err(why), ""),
                                    Ok((next, writes)) => {
                                        took(Ok(next), "");
                                        // And the same, with the power gone before each of its writes but the first.
                                        if world.crashes < limits.crashes {
                                            for cut in 1..writes {
                                                let next = world.after(event, Some(cut), mistake).map(|(mut next, _)| {
                                                    next.crashes += 1;
                                                    next
                                                });
                                                took(next, &format!(" (and dies after {cut} of {writes} writes)"));
                                            }
                                        }
                                    }
                                }
                            }
                            if own.len() > 64 && busy.load(Ordering::SeqCst) < threads {
                                let half = own.len() / 2;
                                queue.lock().unwrap().extend(own.drain(..half));
                            }
                        }
                        busy.fetch_sub(1, Ordering::SeqCst);
                    }
                })
                .unwrap();
        }
    });
    Found {
        states: states.load(Ordering::Relaxed).min(most),
        whole: !cut_short.load(Ordering::Relaxed) && !stop.load(Ordering::Relaxed),
        broken: broken.into_inner().unwrap(),
    }
}

fn env(name: &str, or: u64) -> u64 {
    std::env::var(name).ok().and_then(|n| n.parse().ok()).unwrap_or(or)
}

fn asked_limits() -> Limits {
    Limits {
        terms: env("MODEL_TERMS", 3),
        writes: env("MODEL_WRITES", 1) as u8,
        crashes: env("MODEL_CRASHES", 1) as u8,
        losses: env("MODEL_LOSSES", 1) as u8,
        drops: env("MODEL_DROPS", 0) as u8,
        new: env("MODEL_NEW", 0) == 1,
        own: env("MODEL_OWN", 0) == 1,
        upgrade: env("MODEL_UPGRADE", 0) == 1,
        part: env("MODEL_PART", 0) == 1,
    }
}

fn asked_mistake() -> Mistake {
    match std::env::var("MODEL_MISTAKE").unwrap_or_default().as_str() {
        "NoFence" => Mistake::NoFence,
        "HearsWhileAsking" => Mistake::HearsWhileAsking,
        "ForgetsTheFloor" => Mistake::ForgetsTheFloor,
        "VotesWhileFollowing" => Mistake::VotesWhileFollowing,
        "AsksOnlyOne" => Mistake::AsksOnlyOne,
        "MarkNotKept" => Mistake::MarkNotKept,
        "LeastNotMost" => Mistake::LeastNotMost,
        "FoundsUnready" => Mistake::FoundsUnready,
        "ReadyForgetsTheFloor" => Mistake::ReadyForgetsTheFloor,
        "NoFirstEntry" => Mistake::NoFirstEntry,
        "AsksOnce" => Mistake::AsksOnce,
        "TrustsItsLog" => Mistake::TrustsItsLog,
        "AskingTrustsItsLog" => Mistake::AskingTrustsItsLog,
        "TrustsItsVote" => Mistake::TrustsItsVote,
        "KeepsItsFirst" => Mistake::KeepsItsFirst,
        "MarkBeforeFloor" => Mistake::MarkBeforeFloor,
        "" => Mistake::None,
        other => panic!("no such mistake: {other}"),
    }
}

/// One walk, as the environment asks for it.
#[test]
#[ignore = "run by hand, with the limits given"]
fn one_walk() {
    let mistake = asked_mistake();
    let limits = asked_limits();
    let began = std::time::Instant::now();
    let found = walk(limits, mistake, env("MODEL_DEEP", u64::from(u32::MAX)) as u32, env("MODEL_MOST", 100_000_000));
    println!(
        "{mistake:?} {limits:?}: {} states in {:.1} s, {}",
        found.states,
        began.elapsed().as_secs_f64(),
        if found.whole { "every one within the limits" } else { "cut short" }
    );
    if let Some((why, path)) = &found.broken {
        println!("{why}\nafter {} events:", path.len());
        for (n, event) in path.iter().enumerate() {
            println!("{:>3}. {event}", n + 1);
        }
    } else {
        println!("nothing confirmed was lost");
    }
}

/// Many long runs by chance, longer than the full walk can go: also back to the released build, and more lost disks,
/// one after the other.
#[test]
#[ignore = "run by hand"]
fn random_walk() {
    let limits = asked_limits();
    let mistake = asked_mistake();
    let (long, most) = (env("MODEL_LONG", 80), env("MODEL_SECONDS", 50));
    let settle = env("MODEL_SETTLE", 1);
    let began = std::time::Instant::now();
    let mut x = env("MODEL_SEED", 1).wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
    let mut rnd = move || { x ^= x << 13; x ^= x >> 7; x ^= x << 17; x };
    let (mut runs, mut steps, mut stuck, mut confirmed, mut lost, mut backs) = (0u64, 0u64, 0u64, 0u64, 0u64, 0u64);
    let mut first_stuck = None;
    while began.elapsed().as_secs() < most {
        runs += 1;
        let mut world = World::begin(limits, mistake);
        let mut path: Vec<String> = vec![];
        for _ in 0..long {
            let all = world.events(limits, mistake);
            if all.is_empty() { break; }
            // Mishaps come less often than messages.
            let mut event = all[(rnd() % all.len() as u64) as usize];
            for _ in 0..3 {
                if matches!(event, Event::Crash(_) | Event::Lose(_) | Event::Part { .. } | Event::Back(_) | Event::Upgrade(_) | Event::Elect(_)) && rnd() % 2 == 0 {
                    event = all[(rnd() % all.len() as u64) as usize];
                }
            }
            path.push(world.shown(event));
            let cut = (world.crashes < limits.crashes && rnd() % 12 == 0).then(|| 1 + (rnd() % 3) as usize);
            let before = world.nodes.iter().filter(|node| node.run.is_some()).count();
            match world.after(event, cut, mistake) {
                Ok((mut next, _)) => {
                    let after = next.nodes.iter().filter(|node| node.run.is_some()).count();
                    if cut.is_some() && after < before { next.crashes += 1; path.push("  (dies in it)".to_owned()); }
                    next.tidy();
                    world = next;
                    steps += 1;
                }
                Err(Broken(why)) => {
                    println!("{why}\nafter {} events:", path.len());
                    for (n, event) in path.iter().enumerate() { println!("{:>3}. {}", n + 1, event.chars().take(300).collect::<String>()); }
                    println!("run {runs}");
                    return;
                }
            }
        }
        confirmed += world.confirmed.len() as u64; lost += u64::from(world.losses); backs += u64::from(world.backs);
        if settle > 0 && runs % settle == 0 && let Err(Broken(why)) = world.rests(mistake, None) {
            if why.starts_with("STUCK") {
                stuck += 1;
                if first_stuck.is_none() { first_stuck = Some((why, path)); }
            } else {
                println!("WHILE IT RESTS {why}\nafter {} events:", path.len());
                for (n, event) in path.iter().enumerate() { println!("{:>3}. {}", n + 1, event.chars().take(300).collect::<String>()); }
                return;
            }
        }
    }
    println!("{limits:?}: {runs} runs, {steps} steps, {confirmed} confirmed, {lost} disks lost, {backs} released starts, {stuck} stuck; nothing confirmed was lost");
    if let Some((why, path)) = first_stuck {
        println!("{}", why.chars().take(900).collect::<String>());
        for (n, event) in path.iter().enumerate() { println!("{:>3}. {}", n + 1, event.chars().take(240).collect::<String>()); }
    }
}

/// Two orders a reviewer of our eighth version found. In both a node gives its vote, loses its disk before the answer
/// arrives, and starts again while no node holds an entry of a leader yet.
struct Order(World, Mistake);

impl Order {
    fn step(&mut self, event: Event) -> Result<(), String> {
        let text: String = self.0.shown(event).chars().take(110).collect();
        let (mut next, _) = self.0.after(event, None, self.1).map_err(|Broken(why)| format!("{text}: {why}"))?;
        next.tidy();
        self.0 = next;
        println!("{text}\n    {}", self.0.told());
        Ok(())
    }

    /// Brings the first message that is `of` this kind, if there is one.
    fn brings(&mut self, of: impl Fn(&Message) -> bool) -> Result<bool, String> {
        match self.0.messages.iter().position(of) {
            Some(at) => self.step(Event::Deliver(at)).map(|()| true),
            None => Ok(false),
        }
    }

    /// Node `id` asks both others, and decides.
    fn asks(&mut self, id: u64) -> Result<(), String> {
        for of in (1..=3).filter(|of| *of != id) {
            self.step(Event::Answer { of, to: id })?;
        }
        self.step(Event::Decide(id))
    }

    /// All that leader `from` and node `to` have to say to each other.
    fn talk(&mut self, from: u64, to: u64) -> Result<(), String> {
        for _ in 0..12 {
            if !self.brings(|message| {
                matches!(message, Message::Append { from: f, to: t, .. } if (*f, *t) == (from, to))
                    || matches!(message, Message::Appended { from: f, to: t, .. } if (*f, *t) == (to, from))
            })? {
                break;
            }
        }
        Ok(())
    }

    /// Node 2 asks node 1 for its vote with an old call, and if it gets it, they confirm a change.
    fn second(&mut self) -> Result<bool, String> {
        self.brings(|message| matches!(message, Message::Vote { from: 2, to: 1, .. }))?;
        self.brings(|message| matches!(message, Message::Voted { from: 1, to: 2, .. }))?;
        if self.0.run(2).expect("it runs").eng.leader.is_none() {
            return Ok(false);
        }
        self.talk(2, 1)?;
        self.step(Event::Write(2))?;
        self.talk(2, 1)?;
        Ok(true)
    }
}

/// A new cluster. Only node 1 gets the build with the fence, after it lost its disk.
fn first_order(mistake: Mistake) -> Result<bool, String> {
    let limits = Limits { terms: 1, writes: 1, crashes: 0, losses: 1, drops: 0, new: true, own: false, upgrade: true, part: false };
    let mut it = Order(World::begin(limits, mistake), mistake);
    assert!(it.brings(|message| matches!(message, Message::Vote { from: 3, to: 1, .. }))?, "node 3 asks for votes");
    it.step(Event::Upgrade(1))?;
    it.step(Event::Lose(1))?;
    it.step(Event::Start(1))?;
    it.asks(1)?;
    assert!(it.brings(|message| matches!(message, Message::Voted { from: 1, to: 3, .. }))?, "the vote node 1 has forgotten");
    it.asks(1)?;
    let second = it.second()?;
    it.talk(3, 1)?;
    Ok(second)
}

/// All three have the fence. The released build ran first: node 3 won term 1 and stopped before its first entry.
fn second_order(mistake: Mistake) -> Result<bool, String> {
    let limits = Limits { terms: 2, writes: 1, crashes: 1, losses: 1, drops: 0, new: true, own: true, upgrade: false, part: false };
    let mut it = Order(World::begin(limits, mistake), mistake);
    let won = |committed| VoteOf::<Types>::from_leader_id(crate::type_config::alias::LeaderIdOf::<Types> { term: 1, node_id: 3 }, committed);
    it.0.nodes[2].disk.vote = Some(won(true));
    it.0.nodes[0].disk.vote = Some(won(false));
    for id in 1..=3 {
        it.step(Event::Start(id))?;
    }
    for id in [1, 2, 3, 1] {
        it.asks(id)?;
    }
    assert!(it.brings(|message| matches!(message, Message::Vote { from: 3, to: 1, .. }))?, "node 3 asks for votes");
    it.step(Event::Crash(1))?;
    it.step(Event::Lose(1))?;
    it.step(Event::Start(1))?;
    for id in [1, 1, 2] {
        it.asks(id)?;
    }
    let second = it.second()?;
    // The vote node 1 has forgotten. With this version node 3 waits for it no more: it has taken a higher one.
    it.brings(|message| matches!(message, Message::Voted { from: 1, to: 3, .. }))?;
    it.talk(3, 1)?;
    Ok(second)
}

#[test]
fn a_vote_given_before_the_disk_was_lost() {
    for (name, order) in [("first", first_order as fn(Mistake) -> Result<bool, String>), ("second", second_order)] {
        let planted = order(Mistake::ReadyForgetsTheFloor);
        println!("{name} order, eighth version: {planted:?}\n");
        let ours = order(Mistake::None);
        println!("{name} order, this version: {ours:?}\n");
        assert!(planted.is_err_and(|why| why.contains("LOST")), "the model finds the {name} order");
        assert_eq!(ours, Ok(false), "node 1 gives no second vote in the {name} order");
    }
}

/// A cluster that runs the released build gets the fence. Its leader has written a change that reached nobody, and one
/// follower, with the fence now, follows up to that change. Then the leader loses its disk: nobody holds the change any
/// more. Nothing confirmed is gone. But a node that asks only once waits for it for ever.
#[test]
fn an_entry_that_nobody_holds_any_more() {
    let limits = Limits { terms: 2, writes: 1, crashes: 0, losses: 1, drops: 0, new: false, own: false, upgrade: true, part: false };
    let rests = |mistake| {
        let mut it = Order(World::begin(limits, mistake), mistake);
        let leader = it.0.leader().expect("one leads");
        let node = if leader == 1 { 2 } else { 1 };
        it.step(Event::Write(leader))?;
        it.0.messages.clear();
        it.step(Event::Upgrade(node))?;
        it.step(Event::Start(node))?;
        it.asks(node)?;
        assert!(matches!(it.0.run(node).expect("it runs").mark, Mark::Following { .. }), "it follows");
        it.step(Event::Upgrade(leader))?;
        it.step(Event::Lose(leader))?;
        it.step(Event::Start(leader))?;
        it.0.rests(mistake, None).map_err(|Broken(why)| why)
    };
    let planted = rests(Mistake::AsksOnce);
    println!("asks once: {planted:?}");
    assert!(planted.is_err_and(|why| why.starts_with("STUCK")), "the model finds the mistake");
    assert_eq!(rests(Mistake::None), Ok(()));
}

/// A limit, found by the walk of a new cluster that gets the fence in its first moments. Two nodes took their first
/// entry back for the one of the first leader, and that leader dies for good before they have it. They hold nothing, and
/// nobody can be elected. Nothing was ever confirmed. Once both are started again, they found the cluster.
#[test]
fn two_that_hold_nothing_go_on_once_they_start_again() {
    let limits = Limits { terms: 1, writes: 1, crashes: 0, losses: 1, drops: 0, new: true, own: false, upgrade: true, part: false };
    let mut world = World::begin(limits, Mistake::None);
    let led = VoteOf::<Types>::from_leader_id(crate::type_config::alias::LeaderIdOf::<Types> { term: 2, node_id: 2 }, true);
    for id in 1..=3 {
        world.dies(id);
        world.node(id).disk = Disk { vote: Some(led), mark: Some(Mark::Open), ..Disk::default() };
    }
    world.messages.clear();
    assert!(world.rests(Mistake::None, Some(2)).is_ok());
}
