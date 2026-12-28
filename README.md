# Telegram Course Player

Player local, estilo Netflix, para um curso em vídeo hospedado num canal do Telegram.
Roda **só na sua máquina** (`127.0.0.1`), usando a sua própria conta do Telegram (MTProto via Telethon).

> Os comandos abaixo são do PowerShell. No Linux/macOS use `./run.sh` no lugar de `.\run.ps1` e
> `.venv/bin/python` no lugar de `.\.venv\Scripts\python.exe`.

## Estrutura

```
.env.example          # modelo de configuração (copie para .env)
setup.ps1             # cria venv, instala dependências e compila o frontend
run.ps1 / run.sh      # compila o frontend se mudou e sobe tudo em uma porta só
backend/
  app/
    config.py         # lê o .env (bloqueia host que não seja loopback)
    login.py          # python -m app.login   -> login interativo, grava .session
    dialogs.py        # python -m app.dialogs -> lista diálogos / descobre ID do canal
    serve.py          # python -m app.serve   -> sobe a API em 127.0.0.1
    main.py           # FastAPI + lifespan com UMA conexão Telethon
    sync.py           # python -m app.sync    -> indexa o canal no SQLite
    telegram/         # cliente, resolução do canal
    parser/           # legendas e mensagem de índice
    db/               # modelos SQLite (SQLAlchemy)
    services/         # indexação, sync, catálogo, streaming, downloads
    api/              # rotas HTTP
  tests/
frontend/             # Angular + Tailwind
data/                 # sessão, banco, thumbs, vídeos (fora do git)
```

## 1. Pegar `api_id` e `api_hash`

1. Acesse <https://my.telegram.org> e entre com o seu número (o código chega no app do Telegram).
2. Clique em **API development tools**.
3. Preencha *App title* e *Short name* com qualquer coisa (ex.: `course-player`), plataforma *Desktop*.
4. Copie **App api_id** e **App api_hash**. Não compartilhe esses valores.

## 2. Instalar e configurar (PowerShell)

```powershell
.\setup.ps1          # cria backend\.venv, instala dependências e cria .env
notepad .env         # preencha TG_API_ID, TG_API_HASH (e TG_PHONE, opcional)
```

Requer Python 3.11+ e Node 22.22.3+ (ou 24.15+) para compilar o frontend. O pacote `cryptg` (em `requirements-speed.txt`) é opcional, mas acelera muito o download/streaming.

## 3. Logar no Telegram (só na primeira vez)

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.login
```

Ele pede telefone, o código que chega no app e a senha 2FA (se tiver), tudo no terminal.
A sessão fica em `data\course_player.session`. **Esse arquivo dá acesso à sua conta**: não compartilhe e não versione (já está no `.gitignore`).

## 4. Descobrir o ID do canal

```powershell
.\.venv\Scripts\python.exe -m app.dialogs --channels            # lista canais
.\.venv\Scripts\python.exe -m app.dialogs --search arquitetura  # filtra pelo nome
```

Copie o ID (ex.: `-1001234567890`) ou o `@username` para `TG_CHANNEL` no `.env`. Também aceita link `https://t.me/...` ou link de convite `https://t.me/+...` (desde que você já seja membro). Para conferir:

```powershell
.\.venv\Scripts\python.exe -m app.dialogs --check
```

## 5. Rodar

```powershell
.\run.ps1
```

Abra <http://127.0.0.1:8000>. O backend entrega a interface e a API na mesma porta (docs da API em `/docs`).
O frontend só é recompilado quando o código dele muda.

Para desenvolver o frontend com recarga automática, deixe o backend rodando e, em outro terminal:
`cd frontend; npm start` (abre em <http://127.0.0.1:4200>, com `/api` redirecionado para o backend).

## 6. Sincronizar o canal

Use o botão **Sincronizar canal** na interface ou o terminal:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.sync          # só mensagens novas
.\.venv\Scripts\python.exe -m app.sync --full   # relê tudo
```

Se o servidor estiver rodando, o comando dispara o sync **nele** (via `POST /api/sync`), para não abrir
duas conexões com a mesma sessão. Ao terminar, mostra: módulos na ordem, aulas por módulo, hashtags do
índice sem vídeo no canal e mensagens cuja legenda não bateu com o padrão (essas entram mesmo assim,
usando o índice para descobrir o módulo).

Thumbnails ficam em `data/thumbs/`; aula sem thumbnail recebe um card gerado com o nome do módulo.

## 7. Testar o streaming

Os IDs das aulas começam em 1. Com o servidor rodando:

```powershell
curl.exe -s -D - -o NUL -H "Range: bytes=0-1023" http://127.0.0.1:8000/api/lessons/1/stream
```

Deve responder `206 Partial Content` com `Content-Range: bytes 0-1023/<tamanho>`. Depois abra
<http://127.0.0.1:8000/api/lessons/1/stream> no navegador: o vídeo toca e dá para arrastar a barra.
Se existir o arquivo em `data/videos/<message_id>.mp4`, ele é servido do disco.

## 8. Usar

- **Atalhos no player:** espaço (tocar/pausar), ←/→ (10s), F (tela cheia), N (próxima aula).
- **Progresso:** salvo a cada 10s, ao pausar e ao sair. Acima de 90% a aula conta como concluída.
- **Offline:** o botão *Baixar* (por aula ou módulo) guarda o vídeo em `data/videos/`, um por vez. Um download
  interrompido continua de onde parou quando você clica em *Baixar* de novo. O espaço máximo é
  `VIDEO_CACHE_LIMIT_GB` no `.env` (padrão 50; 0 = sem limite); ao atingir, nada é apagado sozinho.

## Endpoints

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/health` | ping |
| GET | `/api/telegram/status` | conectado/autorizado, usuário logado |
| GET | `/api/telegram/dialogs?only_channels=true` | lista diálogos (para achar o ID) |
| GET | `/api/telegram/channel` | resolve o `TG_CHANNEL` configurado |
| POST | `/api/sync?full=false` | inicia sincronização em segundo plano |
| GET | `/api/sync/status` | fase e progresso do sync |
| GET | `/api/sync/summary` | resumo do que está indexado + último relatório |
| GET | `/api/lessons/{id}/thumb` | thumbnail (ou placeholder SVG) |
| GET/HEAD | `/api/lessons/{id}/stream` | vídeo com suporte a `Range` |
| GET | `/api/modules` | módulos, submódulos, aulas, % concluído |
| GET | `/api/continue-watching` | aulas em andamento, mais recentes primeiro |
| GET | `/api/lessons/{id}` | detalhes, anterior/próxima, aulas do submódulo |
| GET | `/api/search?q=` | busca por título (ignora acentos) |
| PUT | `/api/lessons/{id}/progress` | `{position_seconds, duration}` |
| PUT | `/api/lessons/{id}/completed` | `{completed}` |
| GET | `/api/downloads` | fila de downloads e espaço usado |
| POST/DELETE | `/api/lessons/{id}/download` | baixa / cancela ou remove |
| POST | `/api/modules/{n}/download` | baixa o módulo inteiro |
| GET | `/api/materials/{id}/download` | baixa um material (PDF etc.) |

## Testes

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```
# OmniPlay
