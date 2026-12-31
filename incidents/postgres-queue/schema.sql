-- The official image runs this once, when the database is new.
create database shop;
\connect shop
create table orders (id int primary key, amount int not null, state text not null);
insert into orders select n, 10 + n * 37 % 90, 'new' from generate_series(1, 436) n;
