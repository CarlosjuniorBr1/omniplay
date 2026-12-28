# Projeto: Telegram Course Player (estilo Netflix, uso pessoal/local)

## Objetivo
Construir uma aplicação **local** (roda só na minha máquina, em `127.0.0.1`) que:
1. Conecta na **minha conta do Telegram** e lê um canal que tem um curso em vídeo.
2. Indexa todas as mensagens de vídeo e organiza em **Módulos → Submódulos → Aulas**, a partir das legendas.
3. Mostra tudo numa interface estilo Netflix (fileiras por módulo, cards com thumbnail).
4. Faz **streaming** dos vídeos direto do Telegram, sem precisar baixar o arquivo inteiro antes.
5. Guarda meu progresso (onde parei em cada aula, aulas concluídas, "continuar assistindo").

Ambiente: **Windows + PowerShell**. Tenho Python, Node e Java instalados. Sei bem Angular e Java/Spring, e também Python.

---

## Stack (obrigatória)
- **Backend:** Python 3.11+ com **FastAPI** + **Telethon** (cliente MTProto).
  - Motivo: a Bot API do Telegram não baixa arquivos > 20 MB, e os vídeos têm de 500 MB a 1 GB. Precisa ser um *user client* (MTProto), usando `api_id`/`api_hash` de https://my.telegram.org.
- **Banco:** SQLite (via SQLModel ou SQLAlchemy).
- **Frontend:** **Angular** (standalone components, versão atual) + Tailwind CSS. Player com `<video>` HTML5 nativo (ou Plyr/Video.js se ajudar).
- **Config:** `.env` (com `.env.example` versionado). `.env`, `*.session` e o banco no `.gitignore`.

---

## Formato dos dados no canal (IMPORTANTE para o parser)

### 1) Mensagem de índice (texto)
O canal tem uma mensagem de índice assim:
```
= 001 - Comece por aqui
#F0001

= 002 - Bônus MBA
#F0002 #F0003 #F0004 ... #F0047

= 004 - Encontros Ao Vivo
#F0048 #F0049 ... #F0079

= 005 - Fundamentos de Arquitetura de solução
#F0080 ... #F0166

= 006 - System Design e Design Docs
#F0167 ... #F0228
```
→ Mapeia **módulo → lista de hashtags** (cada hashtag `#Fxxxx` = 1 aula). Os números dos módulos podem pular (não tem 003).

### 2) Mensagens de vídeo
Cada vídeo tem uma legenda neste formato:
```
#F0065 aula

004 - Encontros Ao Vivo
=001 - Clique para assistir
==014 - Carreira na Microsoft e Arquitetura de Solução na Azure - Indexado por @DevWorldHub
```
Regras do parser:
- `#Fxxxx` → ID da aula (chave única; a ordem numérica é a ordem do curso).
- Linha `NNN - Nome` → módulo.
- Linha `=NNN - Nome` → submódulo.
- Linha `==NNN - Nome` → título da aula (número = ordem dentro do submódulo).
- Remover sufixos tipo `- Indexado por @...` do título.
- Guardar também: `message_id`, duração, tamanho, mime type, e se tem thumbnail.
- O parser tem que ser **tolerante**: se a legenda vier fora do padrão, usar o índice (passo 1) para descobrir o módulo pela hashtag, e usar o texto que tiver (ou "Aula #F0xxx") como título. Registrar em log as mensagens que não fizeram match.
- Também podem existir mensagens que não são vídeo (PDFs, links, materiais). Indexar documentos como "materiais" da aula/módulo quando der para associar; senão ignorar.
- Escrever **testes unitários (pytest)** para o parser usando os exemplos acima.

---

## Funcionalidades

### Backend
1. **Login no Telegram (primeira execução):** script CLI `python -m app.login` que pede telefone/código/2FA no terminal e salva o arquivo `.session`. (Nada de digitar senha pela interface web.)
2. **Seleção do canal:** configurável no `.env` (username, link de convite ou ID). Ter também um endpoint/CLI que lista meus diálogos para eu descobrir o ID do canal.
3. **Sincronização/indexação:** `POST /api/sync` (e CLI `python -m app.sync`) percorre o histórico do canal (`iter_messages`), roda o parser e faz upsert no SQLite. Deve ser incremental (só mensagens novas desde o último `message_id`). Tratar `FloodWaitError` (esperar o tempo pedido e continuar).
4. **Thumbnails:** baixar a thumbnail de cada vídeo (`download_media(..., thumb=-1)`), cachear em disco (`data/thumbs/`), servir em `GET /api/lessons/{id}/thumb`. Fallback: placeholder gerado com o nome do módulo.
5. **Streaming com suporte a HTTP Range** (`GET /api/lessons/{id}/stream`):
   - Ler o header `Range`, responder `206 Partial Content` com `Content-Range`, `Accept-Ranges: bytes`, `Content-Length` corretos.
   - Usar `client.iter_download(media, offset=..., request_size=...)` respeitando o alinhamento exigido pelo Telegram (offset múltiplo de 4096 e chunk múltiplo de 4096, máx. 1 MB) — alinhar para baixo e descartar os bytes extras no início.
   - Precisa permitir **arrastar a barra do vídeo** (seek) sem travar.
   - Re-obter a mensagem se a `file_reference` expirar.
6. **Cache opcional em disco:** botão "baixar para offline" por aula/módulo; se o arquivo existir em `data/videos/`, servir do disco (com Range também). Mostrar progresso do download. Limite de cache configurável.
7. **Progresso:** `PUT /api/lessons/{id}/progress` com `{position_seconds, duration}`; marca como concluída automaticamente acima de 90%. Endpoint para marcar/desmarcar concluída manualmente.
8. **API de catálogo:**
   - `GET /api/modules` → módulos com submódulos, aulas, % concluído.
   - `GET /api/continue-watching` → aulas iniciadas e não concluídas, mais recentes primeiro.
   - `GET /api/lessons/{id}` → detalhes + próxima/anterior aula.
   - `GET /api/search?q=` → busca por título.

### Frontend (estilo Netflix, tema escuro)
1. **Home:**
   - Banner/hero com a aula do "Continuar assistindo" mais recente.
   - Fileira "Continuar assistindo".
   - Uma fileira horizontal por módulo (scroll horizontal com setas), cards com thumbnail, título, duração e barra de progresso vermelha embaixo.
2. **Página do módulo:** lista de submódulos e aulas (estilo lista de episódios), com ✓ nas concluídas e % do módulo.
3. **Player:**
   - Tela cheia/teatro, retoma de onde parei.
   - Velocidade 1x / 1.25x / 1.5x / 1.75x / 2x (lembrar a última escolhida).
   - Atalhos: espaço (play/pause), ←/→ (±10s), F (tela cheia), N (próxima aula).
   - Ao terminar: contagem de 5s e vai para a próxima aula automaticamente (cancelável).
   - Salvar progresso a cada ~10s e ao sair da página.
   - Lista lateral com as outras aulas do submódulo.
4. **Busca** no topo.
5. **Botão "Sincronizar canal"** com indicador de progresso.
6. Responsivo (funcionar bem no notebook; celular é bônus).

---

## Requisitos não funcionais
- Bind **somente em `127.0.0.1`** (não expor na rede, não publicar online).
- Uma única conexão Telethon compartilhada (iniciada no `lifespan` do FastAPI), sem abrir várias sessões.
- Logs claros no console.
- Rodar no Windows sem gambiarra: scripts `run.ps1` (sobe back + front) e instruções no README.
- Opcional: `docker-compose.yml`.
- Código organizado: `backend/app/{telegram,parser,api,db,services}`, `frontend/`.

---

## Entregas por etapas (faça nesta ordem, me mostrando o resultado de cada uma)
1. **Setup + login:** estrutura do repo, `.env.example`, script de login, listar diálogos.
2. **Parser + testes:** parser das legendas e do índice, com pytest passando.
3. **Sync:** indexação do canal no SQLite + thumbnails. Mostrar no terminal um resumo: nº de módulos, aulas por módulo, mensagens sem match.
4. **Streaming:** endpoint com Range funcionando; testar com `curl -H "Range: bytes=0-1023"` e abrindo no navegador com seek.
5. **Frontend:** home, página de módulo, player.
6. **Progresso:** continuar assistindo, concluídas, autoplay da próxima.
7. **Extras:** busca, download offline, atalhos.

## Critérios de aceite
- Consigo rodar com 1 comando no PowerShell depois do login inicial.
- Todos os módulos do índice aparecem, na ordem certa, com as aulas na ordem certa.
- Um vídeo de ~800 MB começa a tocar em poucos segundos e o seek funciona.
- Fecho o navegador, abro de novo, e a aula continua de onde parei.
- README explica: como pegar `api_id`/`api_hash`, como logar, como descobrir o ID do canal, como rodar.
