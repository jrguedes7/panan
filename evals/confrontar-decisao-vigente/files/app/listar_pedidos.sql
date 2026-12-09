SELECT id, situacao
FROM pedidos
WHERE cliente_id = :cliente_id
ORDER BY id DESC
LIMIT 50;
