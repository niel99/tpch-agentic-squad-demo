-- Versioned build (stg_tpch). Own objects use their own schema in the build file (default catalog);
-- upstream products are attached read-only as up_<product>; raw as raw. Views are materialised as tables.
-- Staging: 1:1 with raw, typed and renamed (table prefix dropped). No row filtering.
CREATE OR REPLACE TABLE staging.stg_region AS
SELECT r_regionkey::INTEGER AS region_key, r_name::VARCHAR AS region_name FROM raw.region;

CREATE OR REPLACE TABLE staging.stg_nation AS
SELECT n_nationkey::INTEGER AS nation_key, n_name::VARCHAR AS nation_name, n_regionkey::INTEGER AS region_key FROM raw.nation;

CREATE OR REPLACE TABLE staging.stg_supplier AS
SELECT s_suppkey::BIGINT AS supplier_key, s_name::VARCHAR AS supplier_name, s_nationkey::INTEGER AS nation_key,
       s_acctbal::DECIMAL(15,2) AS supplier_acctbal
FROM raw.supplier;

CREATE OR REPLACE TABLE staging.stg_customer AS
SELECT c_custkey::BIGINT AS customer_key, c_name::VARCHAR AS customer_name, c_nationkey::INTEGER AS nation_key,
       c_acctbal::DECIMAL(15,2) AS customer_acctbal, c_mktsegment::VARCHAR AS market_segment
FROM raw.customer;

CREATE OR REPLACE TABLE staging.stg_part AS
SELECT p_partkey::BIGINT AS part_key, p_name::VARCHAR AS part_name, p_mfgr::VARCHAR AS mfgr, p_brand::VARCHAR AS brand,
       p_type::VARCHAR AS part_type, p_size::INTEGER AS part_size, p_container::VARCHAR AS container,
       p_retailprice::DECIMAL(15,2) AS retail_price
FROM raw.part;

CREATE OR REPLACE TABLE staging.stg_partsupp AS
SELECT ps_partkey::BIGINT AS part_key, ps_suppkey::BIGINT AS supplier_key, ps_availqty::BIGINT AS avail_qty,
       ps_supplycost::DECIMAL(15,2) AS supply_cost_unit
FROM raw.partsupp;

CREATE OR REPLACE TABLE staging.stg_orders AS
SELECT o_orderkey::BIGINT AS order_key, o_custkey::BIGINT AS customer_key, o_orderstatus::VARCHAR AS order_status,
       o_totalprice::DECIMAL(15,2) AS order_total_price, o_orderdate::DATE AS order_date,
       o_orderpriority::VARCHAR AS order_priority
FROM raw.orders;

CREATE OR REPLACE TABLE staging.stg_lineitem AS
SELECT l_orderkey::BIGINT AS order_key, l_linenumber::BIGINT AS line_number, l_partkey::BIGINT AS part_key,
       l_suppkey::BIGINT AS supplier_key, l_quantity::DECIMAL(15,2) AS quantity,
       l_extendedprice::DECIMAL(15,2) AS extended_price, l_discount::DECIMAL(15,2) AS discount_rate,
       l_tax::DECIMAL(15,2) AS tax_rate, l_returnflag::VARCHAR AS return_flag, l_linestatus::VARCHAR AS line_status,
       l_shipdate::DATE AS ship_date, l_commitdate::DATE AS commit_date, l_receiptdate::DATE AS receipt_date,
       l_shipinstruct::VARCHAR AS ship_instruct, l_shipmode::VARCHAR AS ship_mode
FROM raw.lineitem;
