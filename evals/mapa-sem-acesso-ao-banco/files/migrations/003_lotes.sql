CREATE TABLE lote (
  id BIGSERIAL PRIMARY KEY,
  descricao TEXT,
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A FK fica para depois: a carga inicial tem lotes antigos que ainda não foram migrados.
ALTER TABLE transferencia ADD COLUMN lote_id BIGINT;
