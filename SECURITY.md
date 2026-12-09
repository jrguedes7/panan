# Política de segurança

As skills Panan orientam agentes que executam comandos e leem bancos de dados. Uma falha nas instruções, nos scripts ou no processo de publicação pode expor credenciais, dados ou ambientes de quem as instala.

## Relatar uma vulnerabilidade

Use o relato privado de vulnerabilidades do GitHub na aba **Security** do repositório, em **Report a vulnerability**. Evite issues públicas para problemas de segurança. Descreva o arquivo ou a instrução afetada, o cenário que leva ao problema e o impacto esperado. Retire credenciais, dados reais e nomes de clientes do relato. [Abrir relato privado](https://github.com/jrguedes7/panan/security/advisories/new)

## Versões cobertas

As correções entram na branch `main` e são incluídas nas versões estáveis publicadas. Use a versão estável mais recente para receber as correções acumuladas. [Releases](https://github.com/jrguedes7/panan/releases) · [Guia de instalação](INSTALACAO.md#instalar-uma-versão-estável)

## O que conta como vulnerabilidade

- Instruções que levem o agente a escrever em banco compartilhado, executar planos com efeito colateral ou ignorar a confirmação explícita do usuário.
- Scripts que gravem segredos em texto, sobrescrevam arquivos existentes ou executem código vindo do banco ou do projeto investigado.
- Falhas no HTML exportado que permitam executar conteúdo do catálogo ou enviar dados pela rede.
- Mudanças na verificação de atualização que façam download ou execução de código.
