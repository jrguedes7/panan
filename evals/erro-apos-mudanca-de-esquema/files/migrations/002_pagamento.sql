CREATE TABLE pagamento (
  id INTEGER PRIMARY KEY,
  pedido_id INTEGER NOT NULL REFERENCES pedido (id),
  valor NUMERIC NOT NULL,
  pago_em TEXT,
  metodo TEXT NOT NULL
);
