# DJ Cativeiro v0.6 | Refatoração

## Instalação no Windows
1. Pare o bot (Ctrl+C) e faça uma cópia da pasta atual.
2. Extraia todo o ZIP na raiz do projeto existente, ao lado do `.env`.
   Aceite substituir os arquivos Python; preserve `.venv`, `.env`, requirements.txt e seus outros arquivos.
3. No terminal do VS Code, com a venv ativa, execute:
   `python -m compileall -q main.py config.py cogs services views utils tests player.py sources.py`
4. Execute `python -m unittest discover -s tests -v`.
5. Execute `python main.py`. Atualize o Discord com Ctrl+R.

## Organização
- main.py: inicialização, status e /ping.
- config.py: valores ajustáveis não secretos.
- cogs/music.py: comandos, controle de voz e manutenção.
- services/models.py: dados de uma faixa.
- services/player.py: estado, fila, histórico, reprodução e controle.
- services/downloader.py: processo de download temporário autorizado.
- services/audio.py: fonte PCM e sinalização de limpeza.
- services/sources.py: metadados e validação de links.
- views/embeds.py: representação visual dos dados.
- views/music_panel.py: botões do painel.
- views/panel_manager.py: publicação, atualização e encerramento do painel.
- utils/formatters.py: formatação de duração.
- player.py e sources.py na raiz: reexportações de compatibilidade. Não contêm a implementação.
- tests/test_player.py: testes unitários e simulações de reprodução.

## Alterações funcionais
O player enviado não possuía `history` ou `previous()`, apesar de o cog já os utilizar.
Foram implementados histórico de até 20 faixas e retorno à anterior. Para não exceder a fila de 20,
o retorno exige espaço para duas faixas; caso contrário, remova músicas da fila antes.
O histórico fica em memória e não registra necessariamente músicas interrompidas por stop.
Os 17 comandos do cog e 9 botões foram preservados. /ping continua em main.py.

## Validação
Sintaxe de todos os arquivos conferida. Treze testes passaram em ambiente com Discord simulado;
não houve conexão real a Discord, FFmpeg ou yt-dlp nesse ambiente. Teste no seu Windows.
Não altere as versões das bibliotecas nem compartilhe seu .env.
Playlists completas, persistência e painel fixo entre reinícios não foram implementados.
