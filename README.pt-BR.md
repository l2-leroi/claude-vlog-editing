# Claude Vlog Editing

[English](README.md) · **Português (Brasil)**

Um guia público de edição de vlogs com o [Claude Code](https://claude.com/claude-code): o fluxo de
trabalho, os prompts e as pequenas ferramentas que tornam o processo repetível.

## O que é este repositório

- **O método, não o material.** Documenta *como* a edição é feita (etapas, decisões, prompts e
  scripts) para que qualquer pessoa possa reutilizá-lo com as próprias gravações.
- **Bilíngue.** Todo documento existe em inglês e em português do Brasil.
- **Código em inglês.** Código, identificadores, comentários e mensagens de commit são em inglês.

## O que este repositório nunca contém

Este repositório é público. Ele nunca guarda:

- Gravações brutas, vídeos exportados, áudio, miniaturas ou arquivos de projeto de editor de vlogs reais
- Transcrições ou legendas de gravações reais
- Dados pessoais: nomes, rostos, vozes, localizações, metadados GPS/EXIF, e-mails, telefones
- Credenciais de qualquer tipo: chaves de API, tokens, arquivos `.env`, configurações locais do Claude
- Caminhos específicos da máquina (por exemplo, `/Users/<nome>/...`)

Os exemplos usam marcadores como `<footage-dir>` ou dados de amostra sintéticos.

## Fluxo de trabalho

_O passo a passo da edição será documentado aqui conforme for publicado._ Guias publicados até agora:

- [Mixar o áudio de mais de uma gravação](docs/mixing-audio-sources.pt-BR.md): som de fundo que vaza a voz
  de quem fala, e falas que se perdem na mixagem

## Estrutura do repositório

| Caminho | Conteúdo |
| --- | --- |
| `README.md` / `README.pt-BR.md` | Esta visão geral |
| `CLAUDE.md` / `CLAUDE.pt-BR.md` | Instruções para assistentes de IA que trabalham neste repositório |
| `LICENSE` | Licença MIT (somente em inglês: o texto legal não é traduzido) |
| `docs/` | Guias do fluxo, cada um como `<nome>.md` + `<nome>.pt-BR.md` |
| `scripts/` | Scripts auxiliares, somente em inglês (criada junto com o primeiro script) |

## Como contribuir

- Escreva cada documento nos dois idiomas e mantenha-os sincronizados: mesmas seções, mesma ordem.
- Confira as [regras de privacidade](#o-que-este-repositório-nunca-contém) antes de abrir um pull request.
- Usando um assistente de IA? Ele segue o [CLAUDE.md](CLAUDE.md) (tradução: [CLAUDE.pt-BR.md](CLAUDE.pt-BR.md)).

## Licença

[MIT](LICENSE). O texto da licença fica somente em inglês, que é a versão oficial.
