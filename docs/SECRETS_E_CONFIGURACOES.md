# Padrão de Configurações e Gestão de Segredos (Env Vars & Secrets)
> **Norma Técnica de Governança de Configurações e Criptografia**  
> *Hospital das Clínicas da UFPE (HC-UFPE / EBSERH)*

---

## 🏛️ 1. Princípios Fundamentais

Para garantir a **segurança da informação corporativa** e a **padronização arquitetural** em todos os sistemas desenvolvidos no HC-UFPE, a gestão de variáveis de ambiente deve seguir os seguintes princípios:

1. **Separação Estrita de Código e Configuração:** NENHUMA senha, chave de API, DSN de banco ou credencial de serviço pode ser gravada diretamente no código-fonte Python ou TypeScript (*hardcoded*).
2. **Isolamento de Segredos (`.gitignore`):** O arquivo `.env` contendo as senhas reais de produção/homologação NUNCA deve ser comitado no Git.
3. **Gabarito Transparente (`.env.example`):** O repositório deve manter sempre o arquivo `.env.example` atualizado com o mapa de todas as variáveis utilizadas pelo sistema, contendo apenas valores de exemplo fictícios/placeholders.
4. **Validação na Inicialização:** O backend deve validar na inicialização (`src/config.py`) se todas as variáveis necessárias foram fornecidas.

---

## 📋 2. Mapa de Variáveis de Ambiente do Framework

| Variável | Categoria | Tipo | Obrigatório | Descrição / Exemplo Fictício |
| :--- | :--- | :---: | :---: | :--- |
| `ENV` | Servidor | String | Sim | `development` ou `production` |
| `LOG_LEVEL` | Servidor | String | Sim | `info`, `debug`, `warning`, `error` |
| `ALLOWED_ORIGINS` | Servidor | String | Sim | Domínios permitidos para CORS (ex: `*` ou `http://10.34.0.192`) |
| `APP_DB_URL` | Banco Local | String | Sim | DSN do banco SQLite local (`sqlite+aiosqlite:///data/app.db`) |
| `SOLICITACAO_CSV_PATH` | AGHU (dev) | String | Não | CSV exportado do AGHU, mantido fora do Git (padrão: `data/privado/solicitacoes.csv`) |
| `AP_REQUEST_PROVIDER` | Recepção (dev) | String | Sim | `mock` (único provedor implementado; restrito a `development`/`test`) |
| `AP_REQUEST_FIXTURE` | Recepção (dev) | String | Não | Carga inicial da Recepção: `demo` (padrão), `minimal` ou `csv` (lê `SOLICITACAO_CSV_PATH`) |
| `AP_CSV_SEED_LIMITE` | Recepção (dev) | Int | Não | Com `csv`: máximo de solicitações distintas semeadas, as mais recentes (padrão: `200`, ≥ 1) |
| `AP_CSV_SEED_DATA_INICIO` | Recepção (dev) | Data | Não | Com `csv`: semeia só solicitações a partir de `AAAA-MM-DD` (vazio = sem filtro) |
| `POSTGRES_DSN` | AGHU | String | Não | DSN PostgreSQL do AGHU (`postgresql+asyncpg://user:pass@host:5432/db`) |
| `ORACLE_DSN` | AGHU | String | Não | DSN Oracle do AGHU (`oracle+oracledb://user:pass@host:1521/service`) |
| `AP_DOCUMENTS_DIR` | Documentos Clínicos | String | Não | Diretório controlado onde os binários de documentos (ex.: PDF de resultado externo da IHQ) são gravados com nome opaco UUID (padrão: `data/documentos`). Nunca deve conter dados pessoais no nome do arquivo. |
| `AP_MAX_PDF_BYTES` | Documentos Clínicos | Int | Não | Tamanho máximo em bytes aceito para upload de PDFs clínicos (padrão: `10485760` = 10 MiB; deve ser > 0). |
| `AD_URL` | Segurança AD | String | Não* | Servidores de AD (`ldap://servidor-ad1.ebserhnet.ebserh.gov.br:389`). *Se vazio, ativa o Mock. |
| `AD_BASEDN` | Segurança AD | String | Sim | Árvore base do AD (`DC=ebserhnet,DC=gov,DC=br`) |
| `AD_BIND_USER` | Segurança AD | String | Não | Conta de serviço para busca de grupos (`EBSERHNET\usuario_servico`) |
| `AD_BIND_PASSWORD` | Segurança AD | String | Não | Senha da conta de serviço |
| `JWT_SECRET` | Criptografia | String | Sim | Chave forte usada para assinar Tokens JWT |
| `JWT_EXP_HOURS` | Criptografia | Int | Sim | Validade do Access Token em horas (padrão: `24`) |
| `REFRESH_TOKEN_EXP_DAYS` | Criptografia | Int | Sim | Validade do Cookie HttpOnly em dias (padrão: `30`) |

### Carga inicial da Recepção (`AP_REQUEST_FIXTURE`)

- `demo` / `minimal`: solicitações e casos inteiramente fictícios.
- `csv`: no startup, lê `SOLICITACAO_CSV_PATH` com o mesmo mapeamento de `GET /api/solicitacoes`, pega as `AP_CSV_SEED_LIMITE` solicitações mais recentes (a partir de `AP_CSV_SEED_DATA_INICIO`, se informada) e as grava agrupadas por `<codigo>:<tipo>`. Se o arquivo não existir ou não puder ser lido, o backend **não sobe** (não há fallback para a fixture fictícia).
- A carga é idempotente: só insere grupos que ainda não existem e nunca sobrescreve o estado local (recebimentos, devoluções etc.).
- **Trocar de fixture não limpa o banco:** o que já foi semeado continua lá. Para recomeçar só com a nova carga, apague `data/app.db` antes de subir o backend — isso apaga **todo** o estado local da aplicação (casos, macroscopia, IHQ, laudos, usuários cadastrados etc.), não só a Recepção.
- Use `csv` apenas em desenvolvimento, com o CSV fora do Git (`data/privado/`). Testes usam somente o CSV fictício de `tests/fixtures/`.

---

## 🔒 3. Boas Práticas de Implantação e Deploy

### 1. Servidores Linux VM (`systemd`)
Ao implantar o serviço no Linux via `systemd`, referencie o arquivo `.env` diretamente no arquivo de unidade `/etc/systemd/system/meu-sistema.service`:
```ini
[Service]
EnvironmentFile=/caminho/para/o/projeto/.env
ExecStart=/caminho/para/o/projeto/.venv/bin/uvicorn src.main:app --host 0.0.0.0 --port 8000
```

### 2. Contêineres (`Podman` / `Docker`)
Em implantações baseadas em contêineres, passe o arquivo de ambiente através da diretiva `env_file` no `compose.yaml`:
```yaml
services:
  app:
    build: .
    env_file:
      - .env
    ports:
      - "8000:8000"
```
