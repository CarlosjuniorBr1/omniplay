# OmniPlay

Player local, estilo Netflix, para assistir a cursos em vídeo hospedados num canal do Telegram.

O OmniPlay lê o canal com a sua própria conta, organiza os vídeos em **módulos → submódulos → aulas** e
transmite direto do Telegram, sem baixar o arquivo inteiro antes. Tudo roda na sua máquina: o servidor só
aceita conexões locais (`127.0.0.1`).

## Recursos

- **Streaming com seek:** arraste a barra do vídeo para qualquer ponto.
- **Continuar assistindo:** a posição é salva a cada 10 s, ao pausar e ao sair. A partir de 90%, a aula conta como concluída.
- **Offline:** baixe uma aula ou um módulo inteiro. Downloads interrompidos podem ser retomados.
- **Sincronização incremental:** busca só as mensagens novas do canal.
- **Busca** por título, ignorando acentos.
- **Materiais:** PDFs e outros arquivos associados às aulas.

**Stack:** Python, FastAPI, Telethon (MTProto) e SQLite no backend; Angular e Tailwind CSS no frontend.

## Requisitos

- Python 3.11+
- Node.js 22.22.3+ ou 24.15+ (para compilar o frontend)
- Uma conta do Telegram que já seja membro do canal
- Um canal com legendas no [formato esperado](#formato-do-canal)

## Instalação

### 1. Obtenha as credenciais do Telegram

1. Entre em <https://my.telegram.org> com o seu número (o código chega no app do Telegram).
2. Abra **API development tools**.
3. Preencha *App title* e *Short name* com qualquer valor (ex.: `course-player`) e escolha a plataforma *Desktop*.
4. Copie o **App api_id** e o **App api_hash**.

### 2. Instale as dependências

**Windows (PowerShell)**

```powershell
.\setup.ps1
```

**Linux / macOS**

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python -m pip install -r backend/requirements-speed.txt   # opcional
cp .env.example .env
```

O `requirements-speed.txt` instala o `cryptg`, que acelera bastante o streaming e os downloads. Se ele não
instalar no seu sistema, pode seguir sem ele.

### 3. Preencha o `.env`

Informe `TG_API_ID` e `TG_API_HASH`. Em `TG_PHONE`, coloque o seu número ou deixe vazio para digitá-lo no
login. O `TG_CHANNEL` é preenchido no passo 5.

### 4. Faça login no Telegram

Ative o ambiente virtual. Os comandos `python -m app.…` deste README devem ser executados dentro de
`backend/`, com ele ativo:

```powershell
# Windows
cd backend
.\.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
cd backend
source .venv/bin/activate
```

Depois, faça o login (só na primeira vez):

```bash
python -m app.login
```

O terminal pede o código recebido no app e a senha de duas etapas, se houver.

> [!WARNING]
> O arquivo `data/course_player.session` dá acesso à sua conta do Telegram. Não compartilhe esse arquivo nem
> o `.env`. Ambos já estão no `.gitignore`.

### 5. Escolha o canal

```bash
python -m app.dialogs --channels            # lista canais e supergrupos
python -m app.dialogs --search arquitetura  # filtra pelo nome
```

Copie o ID para `TG_CHANNEL` no `.env` e confira:

```bash
python -m app.dialogs --check
```

`TG_CHANNEL` também aceita `@username`, `https://t.me/...` e links de convite `https://t.me/+...`.

## Uso

Na raiz do projeto:

```powershell
.\run.ps1     # Windows
```

```bash
./run.sh      # Linux / macOS
```

Abra <http://127.0.0.1:8000> e clique em **Sincronizar canal** para carregar as aulas. O frontend é compilado
na primeira execução e depois só quando o código dele muda.

### Atalhos do player

| Tecla | Ação |
|---|---|
| Espaço | Tocar / pausar |
| ← / → | Voltar / avançar 10 s |
| F | Tela cheia |
| N | Próxima aula |

### Sincronizar pelo terminal

```bash
python -m app.sync          # só mensagens novas
python -m app.sync --full   # relê o canal inteiro
```

No fim, o comando mostra os módulos encontrados, as hashtags do índice sem vídeo e as mensagens com legenda
fora do padrão. Se o servidor estiver rodando, a sincronização acontece nele, para não abrir duas conexões com
a mesma sessão.

### Assistir offline

O botão **Baixar** salva os vídeos em `data/videos/`, um por vez. Se um download for interrompido, clique em
**Baixar** de novo para continuar de onde parou. Ao atingir `VIDEO_CACHE_LIMIT_GB`, novos downloads falham com
um aviso; nada é apagado automaticamente.

## Formato do canal

As aulas são identificadas por hashtags `#F0001`, `#F0002` etc., cuja ordem numérica é a ordem do curso.

**Legenda de cada vídeo:**

```text
#F0065 aula

004 - Encontros Ao Vivo
=001 - Clique para assistir
==014 - Carreira na Microsoft
```

`NNN` é o módulo, `=NNN` o submódulo e `==NNN` a aula.

**Mensagem de índice**, que relaciona módulos e hashtags (`...` indica um intervalo):

```text
= 001 - Comece por aqui
#F0001

= 002 - Bônus MBA
#F0002 #F0003 ... #F0047
```

Vídeos com legenda fora do padrão também são incluídos, usando o índice para descobrir o módulo.

## Configuração

Variáveis do `.env`:

| Variável | Padrão | Descrição |
|---|---|---|
| `TG_API_ID` / `TG_API_HASH` | – | Credenciais da API do Telegram (obrigatórias) |
| `TG_PHONE` | – | Telefone em formato internacional (opcional) |
| `TG_CHANNEL` | – | Canal do curso: ID, `@username` ou link |
| `TG_SESSION` | `data/course_player` | Caminho do arquivo de sessão, sem `.session` |
| `DATA_DIR` | `data` | Pasta do banco, thumbnails e vídeos |
| `VIDEO_CACHE_LIMIT_GB` | `50` | Espaço máximo para vídeos offline (`0` = sem limite) |
| `API_HOST` | `127.0.0.1` | Endereço do servidor (só aceita loopback) |
| `API_PORT` | `8000` | Porta do servidor |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` ou `ERROR` |

## Desenvolvimento

```text
backend/
  app/
    api/         # rotas HTTP
    db/          # modelos SQLite (SQLAlchemy)
    parser/      # legendas e mensagem de índice
    services/    # indexação, sync, catálogo, streaming, downloads
    telegram/    # cliente Telethon e resolução do canal
  tests/
frontend/        # Angular + Tailwind CSS
data/            # sessão, banco, thumbnails e vídeos (fora do git)
```

Para recarregar automaticamente, use dois terminais:

```bash
# Terminal 1, em backend/ com o ambiente virtual ativo
python -m app.serve --reload

# Terminal 2, em frontend/
npm ci        # só na primeira vez
npm start     # http://127.0.0.1:4200, com /api redirecionado para a porta 8000
```

Testes do backend:

```bash
python -m pytest
```

### API

Com o servidor rodando, a documentação interativa fica em <http://127.0.0.1:8000/docs>.

<details>
<summary>Lista de endpoints</summary>

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/health` | Verifica se o servidor está no ar |
| GET | `/api/telegram/status` | Estado da conexão e usuário logado |
| GET | `/api/telegram/dialogs?only_channels=true` | Lista diálogos |
| GET | `/api/telegram/channel` | Resolve o `TG_CHANNEL` configurado |
| POST | `/api/sync?full=false` | Inicia a sincronização em segundo plano |
| GET | `/api/sync/status` | Fase e progresso da sincronização |
| GET | `/api/sync/summary` | Resumo do que está indexado e último relatório |
| GET | `/api/modules` | Módulos, submódulos, aulas e % concluído |
| GET | `/api/continue-watching` | Aulas em andamento, mais recentes primeiro |
| GET | `/api/search?q=` | Busca por título |
| GET | `/api/lessons/{id}` | Detalhes, aula anterior/próxima e aulas do submódulo |
| GET | `/api/lessons/{id}/thumb` | Thumbnail (ou placeholder SVG) |
| GET/HEAD | `/api/lessons/{id}/stream` | Vídeo, com suporte a `Range` |
| PUT | `/api/lessons/{id}/progress` | Salva `{position_seconds, duration}` |
| PUT | `/api/lessons/{id}/completed` | Marca ou desmarca com `{completed}` |
| GET | `/api/downloads` | Fila de downloads e espaço usado |
| POST/DELETE | `/api/lessons/{id}/download` | Baixa / cancela ou remove |
| POST | `/api/modules/{n}/download` | Baixa o módulo inteiro |
| GET | `/api/materials/{id}/download` | Baixa um material (PDF etc.) |

</details>

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| "Sessão não autorizada" | Rode `python -m app.login` |
| O Telegram recusa `TG_API_ID`/`TG_API_HASH` | Copie os dois valores de novo em <https://my.telegram.org> |
| Canal não encontrado | Confirme que a sua conta é membro e rode `python -m app.dialogs --check` |
| O build do frontend falha | Confira a versão com `node --version` |
| Streaming lento | Instale o `cryptg`: `python -m pip install -r requirements-speed.txt` |

Para testar o streaming isoladamente, peça os primeiros bytes de uma aula. A resposta deve ser
`206 Partial Content`:

```bash
curl -s -D - -o /dev/null -H "Range: bytes=0-1023" http://127.0.0.1:8000/api/lessons/1/stream
```

No Windows, use `curl.exe` e troque `/dev/null` por `NUL`.
