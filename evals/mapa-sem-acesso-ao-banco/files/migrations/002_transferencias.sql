CREATE TABLE transferencia (
  id BIGSERIAL PRIMARY KEY,
  conta_origem_id BIGINT NOT NULL REFERENCES conta (id),
  conta_destino_id BIGINT NOT NULL REFERENCES conta (id),
  valor NUMERIC(14, 2) NOT NULL CHECK (valor > 0),
  estornada_por_id BIGINT UNIQUE REFERENCES transferencia (id),
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE transferencia_tarifa (
  transferencia_id BIGINT PRIMARY KEY REFERENCES transferencia (id),
  valor NUMERIC(14, 2) NOT NULL
);
