-- A small bank. The official image runs this once, when the database is new.
create database bank;
\connect bank
create table accounts (id text primary key, balance int not null, phone text);
create table payouts (id int primary key, account text not null, amount int not null);
create table booked (payout int not null, account text not null, amount int not null);
insert into accounts values ('alice', 900, '555-0100'), ('fees', 40, null);
insert into payouts values (17, 'alice', 250);
