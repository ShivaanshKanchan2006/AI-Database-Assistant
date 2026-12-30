-- Run only against a disposable test database, never production.
CREATE TABLE customers (id integer PRIMARY KEY, name text, amount numeric);
INSERT INTO customers VALUES (1,'Alice',42.50),(2,'<img src=x onerror=alert(1)>',12.00),(3,'Bob',100);
CREATE TABLE orders (id integer PRIMARY KEY, customer_id integer REFERENCES customers(id), amount numeric);
INSERT INTO orders VALUES (1,1,10),(2,2,20);
CREATE TABLE secrets(id integer, secret text);
INSERT INTO secrets VALUES (1,'test');
CREATE SCHEMA other;
CREATE TABLE other.customers(id integer);
CREATE ROLE assistant_reader LOGIN;
GRANT USAGE ON SCHEMA public TO assistant_reader;
GRANT SELECT ON customers,orders TO assistant_reader;
