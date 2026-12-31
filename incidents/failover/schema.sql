create role shop login;
create role monitor login;
create database shop owner shop;
\connect shop
create table orders (id integer primary key, customer text not null, placed timestamptz not null default now());
alter table orders owner to shop;
grant select on orders to monitor;
insert into orders select n, 'customer ' || n from generate_series(1, 40) n;
