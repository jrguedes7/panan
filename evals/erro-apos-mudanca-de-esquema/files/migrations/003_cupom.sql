-- Deploy de 2026-12-08
CREATE TABLE cupom (
  codigo TEXT PRIMARY KEY,
  percentual NUMERIC NOT NULL CHECK (percentual > 0 AND percentual <= 100),
  valido_ate TEXT
);

ALTER TABLE pedido ADD COLUMN cupom_codigo TEXT NOT NULL DEFAULT '';
