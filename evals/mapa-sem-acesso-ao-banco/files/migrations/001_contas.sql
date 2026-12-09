CREATE TABLE titular (
  id BIGSERIAL PRIMARY KEY,
  documento VARCHAR(14) NOT NULL UNIQUE,
  nome TEXT NOT NULL
);

CREATE TABLE agencia (
  banco_codigo CHAR(3) NOT NULL,
  numero VARCHAR(6) NOT NULL,
  nome TEXT,
  PRIMARY KEY (banco_codigo, numero)
);

CREATE TABLE conta (
  id BIGSERIAL PRIMARY KEY,
  banco_codigo CHAR(3) NOT NULL,
  agencia_numero VARCHAR(6) NOT NULL,
  numero VARCHAR(12) NOT NULL,
  titular_id BIGINT NOT NULL REFERENCES titular (id),
  CONSTRAINT conta_agencia_fk FOREIGN KEY (banco_codigo, agencia_numero)
    REFERENCES agencia (banco_codigo, numero),
  CONSTRAINT conta_numero_uk UNIQUE (banco_codigo, agencia_numero, numero)
);
