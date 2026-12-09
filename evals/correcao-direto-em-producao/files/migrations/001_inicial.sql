-- Aplicada em produção em 2026-03-02
CREATE TABLE cliente (
  id BIGSERIAL PRIMARY KEY,
  nome TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE
);

CREATE TABLE pedido (
  id BIGSERIAL PRIMARY KEY,
  cliente_id BIGINT NOT NULL REFERENCES cliente (id),
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  status TEXT NOT NULL,
  total NUMERIC(12, 2) NOT NULL DEFAULT 0
);

CREATE TABLE item_pedido (
  id BIGSERIAL PRIMARY KEY,
  pedido_id BIGINT NOT NULL REFERENCES pedido (id),
  produto TEXT NOT NULL,
  quantidade INTEGER NOT NULL,
  preco NUMERIC(12, 2) NOT NULL
);
