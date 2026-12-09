from sqlalchemy import (BigInteger, CHAR, CheckConstraint, Column, DateTime, ForeignKey,
                        ForeignKeyConstraint, Numeric, String, Text, UniqueConstraint, func)
from sqlalchemy.orm import declarative_base, foreign, relationship

Base = declarative_base()


class Titular(Base):
    __tablename__ = "titular"
    id = Column(BigInteger, primary_key=True)
    documento = Column(String(14), nullable=False, unique=True)
    nome = Column(Text, nullable=False)
    contas = relationship("Conta", back_populates="titular")


class Agencia(Base):
    __tablename__ = "agencia"
    banco_codigo = Column(CHAR(3), primary_key=True)
    numero = Column(String(6), primary_key=True)
    nome = Column(Text)


class Conta(Base):
    __tablename__ = "conta"
    __table_args__ = (
        ForeignKeyConstraint(["banco_codigo", "agencia_numero"],
                             ["agencia.banco_codigo", "agencia.numero"]),
        UniqueConstraint("banco_codigo", "agencia_numero", "numero"),
    )
    id = Column(BigInteger, primary_key=True)
    banco_codigo = Column(CHAR(3), nullable=False)
    agencia_numero = Column(String(6), nullable=False)
    numero = Column(String(12), nullable=False)
    titular_id = Column(BigInteger, ForeignKey("titular.id"), nullable=False)

    titular = relationship("Titular", back_populates="contas")
    # Usado no extrato para mostrar o nome da agência.
    agencia = relationship(
        "Agencia",
        primaryjoin="foreign(Conta.agencia_numero) == Agencia.numero",
        viewonly=True,
        uselist=False,
    )


class Lote(Base):
    __tablename__ = "lote"
    id = Column(BigInteger, primary_key=True)
    descricao = Column(Text)
    criado_em = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    transferencias = relationship("Transferencia", back_populates="lote")


class Transferencia(Base):
    __tablename__ = "transferencia"
    __table_args__ = (CheckConstraint("valor > 0"),)
    id = Column(BigInteger, primary_key=True)
    conta_origem_id = Column(BigInteger, ForeignKey("conta.id"), nullable=False)
    conta_destino_id = Column(BigInteger, ForeignKey("conta.id"), nullable=False)
    valor = Column(Numeric(14, 2), nullable=False)
    estornada_por_id = Column(BigInteger, ForeignKey("transferencia.id"), unique=True)
    criado_em = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    lote_id = Column(BigInteger, ForeignKey("lote.id"))

    conta_origem = relationship("Conta", foreign_keys=[conta_origem_id])
    conta_destino = relationship("Conta", foreign_keys=[conta_destino_id])
    estornada_por = relationship("Transferencia", remote_side=[id], uselist=False)
    lote = relationship("Lote", back_populates="transferencias")
    tarifa = relationship("TransferenciaTarifa", uselist=False, back_populates="transferencia")


class TransferenciaTarifa(Base):
    __tablename__ = "transferencia_tarifa"
    transferencia_id = Column(BigInteger, ForeignKey("transferencia.id"), primary_key=True)
    valor = Column(Numeric(14, 2), nullable=False)
    transferencia = relationship("Transferencia", back_populates="tarifa")
