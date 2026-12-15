# Mixar o áudio de mais de uma gravação

[English](mixing-audio-sources.md) · **Português (Brasil)**

Alguns vídeos pegam a voz de uma gravação e o som de fundo de outra: uma gravação de jogo ou de tela por
baixo de quem fala, ou um b-roll que mantém o próprio som. Aí a mixagem pode dar errado de um jeito difícil
de ouvir na edição e fácil de ouvir no celular.

## O que dá errado

### A voz de quem fala vaza pelo fundo

Programas de gravação de tela costumam captar o microfone junto com o jogo. Enquanto o fundo toca em
sincronia com a voz, a cópia no fundo diz as mesmas palavras e ninguém percebe. Um trecho tirado de outro
momento traz outra frase por baixo da fala, por exemplo num gancho sobre o jogo ou numa explicação com o jogo
em cima. Numa parte sem voz, em que o fundo toca mais alto, essa frase fica bem audível.

### Uma fala de outro microfone se perde na mixagem

Uma fala gravada depois em outro microfone pode soar bem sozinha e mesmo assim ficar incompreensível com o
fundo por baixo. Numa edição, a transcrição automática leu o clipe sozinho palavra por palavra e acertou 1
palavra em 10 com o som do jogo por baixo. Um novo take no mesmo microfone do resto mixou limpo.

## Como checar

O `scripts/check_mix.py` faz as duas checagens na sua máquina, com o whisper.cpp.

**Antes de escolher os trechos de fundo**, liste a fala em cada trecho que você pretende usar:

```bash
scripts/check_mix.py leak <bed-recording> --voice <voice-recording> --offset <seconds> \
  --span 12.0 15.5 --span 40.2 43.0 --model <ggml-model.bin> --vad-model <ggml-silero.bin>
```

O `--offset` é quanto a gravação de fundo está adiantada em relação à gravação da voz: o mesmo deslocamento
usado para sincronizar as duas (`tempo do fundo = tempo da voz + offset`). O script transcreve a gravação
limpa da voz em cada trecho, e não a cópia abafada que está no fundo. Todo trecho marcado como `LEAK` toca
aquela frase por baixo da sua fala.

**Depois de renderizar cada trecho**, confira se ele ainda diz a sua fala:

```bash
scripts/check_mix.py match <segment.mov> --text "a fala que ele deve dizer" --model <ggml-model.bin>
```

Uma nota abaixo de 0,9 quer dizer que o trecho não se lê mais como a fala, então escute. Confira o trecho
já mixado, não o clipe original: só a mixagem mostra esses problemas.

## Regras práticas

- Mantenha o fundo em sincronia com a voz sempre que puder. Um vazamento sincronizado repete as mesmas
  palavras e não atrapalha.
- Quando o fundo vem de outro momento, use um trecho em que a pessoa está calada.
- Numa parte sem voz por cima, nunca use um trecho com fala.
- Se nenhum trecho limpo couber, abaixe mais o fundo sob aquela fala.
- Grave as falas refeitas no mesmo microfone do take principal.

## Próximos passos

Escolher trechos limpos, ou abaixar o fundo, sozinho na hora de renderizar está registrado na
[issue #3](https://github.com/l2-leroi/claude-vlog-editing/issues/3).
