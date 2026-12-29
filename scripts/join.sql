SET memory_limit='3GB';
SET threads=4;
SET preserve_insertion_order=false;
COPY (
    SELECT CASE WHEN l.sku IS NULL THEN 'added'
                WHEN r.sku IS NULL THEN 'removed'
                ELSE 'changed' END AS kind, coalesce(l.sku, r.sku) AS sku
    FROM read_csv('left.csv', all_varchar=true, header=true) l
    FULL OUTER JOIN read_csv('right.csv', all_varchar=true, header=true) r
    ON l.sku = r.sku
    WHERE l IS DISTINCT FROM r
) TO 'join.txt' (FORMAT CSV, HEADER false, DELIMITER ' ');
