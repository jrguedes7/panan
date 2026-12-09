-- Aplicada em produção em 2026-06-18
CREATE TABLE pagamento (
  id BIGSERIAL PRIMARY KEY,
  pedido_id BIGINT NOT NULL REFERENCES pedido (id),
  valor NUMERIC(12, 2) NOT NULL,
  pago_em TIMESTAMPTZ,
  metodo TEXT NOT NULL
);
