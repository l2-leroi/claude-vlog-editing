# CLAUDE.md

[English](CLAUDE.md) · **Português (Brasil)**

> O Claude Code carrega a versão em inglês (`CLAUDE.md`). Este arquivo é a tradução para leitura e
> deve ser mantido sincronizado com ela.

## Propósito

Repositório público que compartilha **a forma de editar vlogs com o Claude**: guias do fluxo de
trabalho, prompts reutilizáveis e pequenos scripts auxiliares. Compartilha apenas o método, nunca o
material.

Se um diretório pai tiver o próprio `CLAUDE.md`, as regras dele não valem aqui. Este arquivo
prevalece em qualquer conflito (por exemplo, o idioma dos commits).

## Regra 1: o repositório é público, então nada privado entra

Antes de criar, editar, adicionar ao stage ou fazer commit de um arquivo, confira se ele não contém
nenhum dos itens abaixo. Na dúvida, deixe de fora e pergunte ao usuário.

- **Mídia:** gravações brutas, vídeos exportados, áudio, fotos ou frames de vlogs reais, miniaturas,
  arquivos de projeto de editor (`.prproj`, `.drp`, `.fcpbundle`, `.aep`, ...). Imagens só são
  permitidas quando forem diagramas ou capturas de tela feitas para a documentação, sem dados
  pessoais e com os metadados EXIF/GPS removidos.
- **Gravações em texto:** transcrições ou legendas de gravações reais.
- **Dados pessoais** do dono do repositório ou de qualquer outra pessoa: nomes, rostos, vozes,
  endereços, localizações, e-mails, telefones, nomes de clientes ou empresas.
- **Segredos:** chaves de API, tokens, senhas, arquivos `.env`, `.claude/settings.local.json`.
- **Caminhos específicos da máquina**, como `/Users/<nome>/...` ou `C:\Users\...`. Use marcadores
  como `<footage-dir>`.
- **Conteúdo de outros projetos locais**, incluindo o que um `CLAUDE.md` pai descreve.

Os exemplos usam marcadores ou dados de amostra sintéticos.

Antes de qualquer commit:

1. Rode `git status` e confirme que não há arquivos inesperados.
2. Adicione caminhos explícitos ao stage. Nunca `git add -A` nem `git add .`.
3. Leia o `git diff --staged` e confira contra a lista acima.

## Regra 2: todo documento em inglês e em português do Brasil

- O inglês é a versão principal. A versão em português fica ao lado, com o sufixo `.pt-BR.md`:
  `README.md` ↔ `README.pt-BR.md`, `docs/<nome>.md` ↔ `docs/<nome>.pt-BR.md`.
- Cada documento começa com uma linha de troca de idioma apontando para a outra versão.
- Mudou um, mude o outro no mesmo commit: mesmas seções, mesma ordem, mesmos exemplos.
- Use português do Brasil (pt-BR), não português europeu.
- Exceção: o `LICENSE` é o texto padrão da licença MIT e fica somente em inglês. Não o traduza.

## Regra 3: código e idioma principal em inglês

Código, nomes de arquivos e pastas, identificadores, comentários, saídas de CLI, mensagens de commit
e descrições de pull request são em inglês. Somente os documentos `.pt-BR.md` são em português.

## Estrutura

| Caminho | Conteúdo |
| --- | --- |
| `README.md` / `README.pt-BR.md` | Visão geral do projeto |
| `CLAUDE.md` / `CLAUDE.pt-BR.md` | Estas instruções |
| `LICENSE` | Licença MIT (somente em inglês) |
| `docs/` | Guias do fluxo (`<nome>.md` + `<nome>.pt-BR.md`) |
| `scripts/` | Scripts auxiliares |

Crie `docs/` e `scripts/` quando existir o primeiro arquivo para elas. Não adicione marcadores vazios.

## Git

- Faça commit ou push somente quando o usuário pedir.
- Abra pull requests a partir de uma branch diferente de `main`.
