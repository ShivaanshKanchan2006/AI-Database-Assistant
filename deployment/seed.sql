CREATE SCHEMA IF NOT EXISTS assistant_app;
REVOKE ALL ON SCHEMA assistant_app FROM PUBLIC;
CREATE TABLE IF NOT EXISTS public.customers (
  id integer PRIMARY KEY, name text NOT NULL, city text NOT NULL
);
CREATE TABLE IF NOT EXISTS public.products (
  id integer PRIMARY KEY, name text NOT NULL, category text NOT NULL,
  price numeric(10,2) NOT NULL, inventory integer NOT NULL
);
CREATE TABLE IF NOT EXISTS public.orders (
  id integer PRIMARY KEY, customer_id integer NOT NULL REFERENCES public.customers(id),
  product_id integer NOT NULL REFERENCES public.products(id),
  quantity integer NOT NULL, amount numeric(10,2) NOT NULL, order_date date NOT NULL
);
INSERT INTO public.customers VALUES
 (1,'Aarav Sharma','Delhi'),(2,'Isha Mehta','Mumbai'),(3,'Rohan Verma','Bengaluru'),
 (4,'Maya Patel','Pune'),(5,'Dev Rao','Hyderabad'),(6,'Neha Singh','Chennai')
ON CONFLICT DO NOTHING;
INSERT INTO public.products VALUES
 (1,'Keyboard','Accessories',2499,8),(2,'Monitor','Displays',15999,15),
 (3,'Mouse','Accessories',1299,3),(4,'Laptop stand','Accessories',1999,24),
 (5,'USB hub','Accessories',1499,5),(6,'Headphones','Audio',3999,12)
ON CONFLICT DO NOTHING;
INSERT INTO public.orders VALUES
 (1,1,2,1,15999,CURRENT_DATE-3),(2,2,1,2,4998,CURRENT_DATE-5),
 (3,3,3,3,3897,CURRENT_DATE-8),(4,1,6,1,3999,CURRENT_DATE-10),
 (5,4,5,2,2998,CURRENT_DATE-12),(6,5,4,1,1999,CURRENT_DATE-18),
 (7,6,2,2,31998,CURRENT_DATE-21),(8,2,6,1,3999,CURRENT_DATE-27)
ON CONFLICT DO NOTHING;
