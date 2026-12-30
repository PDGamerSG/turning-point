-- Last night's batch. It was to be committed here and at the other side together, so it ends prepared.
begin;
update orders set state = 'paid' where id <= 40;
prepare transaction 'batch-417';
