-- The official image runs this once, when the database is new. Graphile Worker adds its own tables by itself.
create database shop;
\connect shop
create table payouts (id int primary key, account text not null, amount int not null);
insert into payouts values (17, 'alice', 250);
