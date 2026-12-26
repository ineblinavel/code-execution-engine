# ⚙️ Code Execution Engine

[![CI](https://github.com/ineblinavel/code-execution-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/ineblinavel/code-execution-engine/actions/workflows/ci.yml)

Motor de execução de código no estilo juiz online. Recebe código-fonte em **C++** ou **Python**, compila e executa contra os casos de teste de um problema dentro de um sandbox **nsjail** e devolve um veredito. A API responde na hora e o julgamento acontece em segundo plano, numa fila **Celery + Redis**.

## Destaques

* **Sandbox no kernel Linux:** cada execução roda em namespaces próprios (PID, mount, rede, IPC, UTS, user), como usuário sem privilégios e com sistema de arquivos mínimo e somente leitura.
* **Limites por cgroup:** memória (64 MB por padrão, configurável por problema) e no máximo 10 processos, o que barra fork bombs. Funciona com cgroup v1 e v2.
* **Filtro seccomp:** syscalls perigosas (`ptrace`, `mount`, `unshare`, `kexec_load`, carga de módulos, `bpf`...) matam o processo, e as de rede (`socket`, `connect`...) falham com `EPERM`.
* **Fila assíncrona:** `POST /submissions` só grava e enfileira (202). Cada worker julga uma submissão por vez, para a medição de tempo não sofrer com disputa de CPU.
* **Juiz completo:** compila uma vez, roda todos os casos, para no primeiro erro e guarda o veredito e o tempo de cada caso.

## Arquitetura

```mermaid
graph LR
    Client[Cliente] -->|POST /submissions| API[FastAPI]
    API -->|grava PENDING| DB[(PostgreSQL)]
    API -->|enfileira| Redis[(Redis)]
    Redis --> Worker[Celery Worker]
    Worker -->|compila e executa| Jail[nsjail sandbox]
    Worker -->|veredito + tempos| DB
    Client -->|GET /submissions/id| API
```

## Vereditos

| Código | Significado |
|--------|-------------|
| `PENDING` | Na fila, ainda não julgada |
| `AC` | Accepted: saída correta em todos os casos |
| `WA` | Wrong Answer: saída diferente da esperada |
| `CE` | Compilation Error: o erro do compilador volta em `compiler_message` |
| `RE` | Runtime Error: código de saída diferente de zero ou syscall bloqueada pelo seccomp |
| `TLE` | Time Limit Exceeded: passou do limite de tempo do problema |
| `MLE` | Memory Limit Exceeded: morto pelo limite de memória do cgroup |
| `IE` | Internal Error: falha do próprio worker |

O comparador ignora espaços no fim das linhas e linhas vazias no fim da saída, mas mantém as linhas em branco do meio.

## Estrutura

```
api/            FastAPI: rotas, modelos SQLModel, schemas e configuração
worker/         Celery: task de julgamento, runner, juiz, comparador e linguagens
worker/sandbox/ Dockerfile do worker (nsjail compilado do código-fonte) e nsjail.cfg
alembic/        Migrações do banco
tests/          Testes com pytest (runner, juiz, task, API e configuração do sandbox)
```

## Como executar

### Pré-requisitos
* Docker e Docker Compose
* Python 3.11+ e `g++` (apenas para rodar os testes localmente)

### Subindo o ambiente completo
```bash
docker compose up --build
```
A API fica disponível em `http://localhost:8000` (Swagger em `/docs`). As migrações do Alembic
rodam automaticamente na inicialização do container da API.

### Exemplo de uso
```bash
# 1. Cria um problema com casos de teste
curl -X POST localhost:8000/problems -H 'Content-Type: application/json' -d '{
  "title": "A + B", "description": "Some dois inteiros", "time_limit_ms": 1000,
  "test_cases": [{"input": "1 2", "expected_output": "3"}]
}'

# 2. Envia uma solução (cpp ou python)
curl -X POST localhost:8000/submissions -H 'Content-Type: application/json' -d '{
  "problem_id": "<id>", "language": "python",
  "source_code": "a, b = map(int, input().split())\nprint(a + b)"
}'

# 3. Consulta o veredito
curl localhost:8000/submissions/<submission_id>
```

Vereditos possíveis: `PENDING`, `AC`, `WA`, `CE`, `RE`, `TLE`, `MLE` e `IE`.

### Variáveis de ambiente
| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `DATABASE_URL` | `postgresql+psycopg2://judge_user:...@localhost:5432/judge_db` | Conexão com o PostgreSQL |
| `REDIS_URL` | `redis://localhost:6379/0` | Broker/backend do Celery |
| `SANDBOX_ENABLED` | `false` | Executa os binários dentro do `nsjail` |
| `NSJAIL_CONFIG` | `worker/sandbox/nsjail.cfg` | Arquivo de configuração do `nsjail` |

### Desenvolvimento local
```bash
pip install -r requirements-dev.txt
pre-commit install
pytest
```

---

## Especificação original

O restante deste documento é a especificação usada para planejar o projeto (requisitos, backlog, decisões de arquitetura e vetores de ataque). Ele mostra o plano inicial; o código acima é a referência do que foi implementado.

**Especificação e Manual de Engenharia: Motor de Execução Segura (Online Judge API)**

Este documento atua como o **Software Requirements Specification (SRS)** e o **Manual de Engenharia** para a criação de um motor de execução assíncrona de códigos em sandbox (Estilo Online Judge). Ele detalha a arquitetura, a stack tecnológica, metodologias ágeis de gestão e o plano de ação passo a passo para o desenvolvimento.

### 1. Visão Geral do Sistema e Fluxo de Julgamento

O sistema é um microserviço back-end robusto projetado para compilar e rodar códigos-fontes submetidos por usuários de forma assíncrona, segura e isolada. 

```mermaid
graph TD
    Client[Cliente / Frontend] -->|1. POST /submit| Gateway[FastAPI Gateway]
    Gateway -->|2. Salva rascunho com ID| DB[(PostgreSQL)]
    Gateway -->|3. Dispara tarefa| Celery[Celery Task Runner]
    Celery -->|4. Gerencia Fila| Redis[(Redis Broker)]
    
    subgraph ExecutionNode [Worker Node]
        Worker[Celery Worker] -->|5. Inicializa| Sandbox[Docker / nsjail Sandbox]
        Sandbox -->|6. Compila & Roda| Code[Código do Usuário]
        Code -->|7. Captura stdout/stderr/limits| Worker
    end
    
    Worker -->|8. Compara Saídas| Judger[Judge Logic]
    Judger -->|9. Atualiza Status com Veredito| DB
    Gateway -.->|10. GET /submission/:id| DB
```

---

### 2. Stack Tecnológica e Detalhamento Técnico

Para construir um sistema de alta performance, seguro e aderente às práticas da indústria de Engenharia de Software, utilizaremos a seguinte stack tecnológica:

| Componente | Tecnologia | Racional Técnico & Configurações Recomendadas |
|------------|------------|----------------------------------------------|
| **API Gateway** | **Python (FastAPI)** | Assíncrono nativo, geração automática de documentação OpenAPI (Swagger), injeção de dependência nativa e facilidade de integração com ORMs. |
| **Fila & Cache** | **Redis** | Broker de mensagens em memória ultrarrápido para gerenciar a fila de execução e salvar o estado das tarefas temporariamente. |
| **Processamento Assíncrono**| **Celery** | Framework padrão em Python para distribuição de tarefas pesadas fora do ciclo de vida da requisição HTTP. |
| **Banco de Dados** | **PostgreSQL** | Banco relacional robusto. Utiliza-se **SQLAlchemy** ou **SQLModel** (com migrações via **Alembic**) para abstração de dados. |
| **Isolamento de SO** | **nsjail (Google)** | Ferramenta leve que cria um sandbox Linux isolado usando Namespaces (PID, Mount, Net, IPC, UTS), Cgroups (limite de CPU/RAM) e filtros Seccomp. |
| **Containerização** | **Docker & Docker Compose** | Orquestração do ambiente de desenvolvimento. Cada worker roda em um container Docker, isolando a rede e arquivos host. |

#### 2.1. Arquitetura do Banco de Dados (PostgreSQL)

O esquema relacional é projetado para rastrear problemas, casos de teste e as submissões de usuários.

```mermaid
erDiagram
    USER {
        uuid id PK
        string username
        string email
        string password_hash
        timestamp created_at
    }
    PROBLEM {
        uuid id PK
        string title
        text description
        integer time_limit_ms
        integer memory_limit_mb
        timestamp created_at
    }
    TEST_CASE {
        uuid id PK
        uuid problem_id FK
        text input
        text expected_output
        boolean is_sample
    }
    SUBMISSION {
        uuid id PK
        uuid user_id FK
        uuid problem_id FK
        string language
        text code_code
        string status
        integer execution_time_ms
        integer memory_used_kb
        text compiler_message
        timestamp submitted_at
    }
    
    USER ||--o{ SUBMISSION : "realiza"
    PROBLEM ||--o{ TEST_CASE : "contem"
    PROBLEM ||--o{ SUBMISSION : "recebe"
```

#### 2.2. Funcionamento do Sandbox com `nsjail`

O uso exclusivo de containers Docker para rodar código arbitrário não é totalmente seguro para plataformas de estilo Online Judge, pois containers Docker normais compartilham o mesmo Kernel do host e possuem privilégios amplos por padrão. A integração do `nsjail` dentro do container Worker mitiga ataques de escape.

##### Exemplo de Comando `nsjail` para Sandbox C++:
```bash
nsjail \
  --chroot /var/box/chroot/ \
  --user 99999 --group 99999 \
  --mode max \
  --time_limit 2 \
  --max_cpus 1 \
  --cgroup_mem_max 67108864 \
  --cgroup_pids_max 10 \
  --disable_clone_newnet \
  --seccomp_policy_file /etc/nsjail.seccomp \
  -- /usr/bin/executable
```
* **`--chroot`**: Impede o código de ler qualquer arquivo fora da pasta isolada.
* **`--user / --group`**: Roda o código como um usuário sem privilégios (`nobody`).
* **`--cgroup_mem_max`**: Limita a RAM do processo a exatamente 64MB no nível de kernel (evita Out Of Memory (OOM) no host).
* **`--cgroup_pids_max`**: Permite no máximo 10 processos ativos para bloquear *Fork Bombs*.
* **`--disable_clone_newnet`**: Desliga namespaces de rede (o código rodado não tem acesso à internet).
* **`--seccomp_policy_file`**: Filtra chamadas de sistema (syscalls). Bloqueia chamadas perigosas como `sys_reboot`, `socket` ou `kill`.

---

### 3. Metodologia de Desenvolvimento e Engenharia de Requisitos (Kanban & Jira)

Para organizar o desenvolvimento deste projeto de forma profissional, utilizaremos metodologias ágeis inspiradas no framework **Scrum** combinadas com a eficiência visual do **Kanban**.

#### 3.1. Quadro Kanban no Jira / Trello
O fluxo de trabalho de cada tarefa seguirá rigorosamente o quadro visual de 6 colunas abaixo:

1. **Backlog (Backlog Geral)**: Lista de ideias de novas funcionalidades e melhorias de longo prazo.
2. **Ready for Development (Refinado / A Fazer)**: Tarefas cujos requisitos foram detalhados e estão prontas para serem desenvolvidas no ciclo/sprint atual.
3. **In Progress (Em Execução)**: Tarefa atualmente sendo implementada. **Regra de WIP (Work In Progress): Máximo 2 tarefas simultâneas** para garantir foco absoluto.
4. **Code Review (Revisão de Código)**: Branch criada, Pull Request aberto no GitHub. O código passa por leitura crítica e rodada de linters automáticos.
5. **Testing/QA (Validação)**: Validação manual ou automatizada localmente para testar casos de borda e comportamentos anômalos.
6. **Done (Concluído)**: Pull Request mesclado na branch `main` com sucesso e verificado funcional.

#### 3.2. Ciclos de Desenvolvimento Solo (Mini-Sprints)
Trabalhar sozinho se beneficia imensamente de rituais condensados:
* **Duração da Sprint**: 1 Semana (7 dias).
* **Planejamento de Sprint (Segunda-feira)**:
  * Escolha quais tarefas do Backlog serão puxadas para "Ready for Development".
  * Estime as tarefas utilizando **Story Points** baseados na complexidade relativa da sequência de Fibonacci (`1, 2, 3, 5, 8`):
    * `1 SP`: Ajuste de interface ou modificação trivial.
    * `2 SP`: Implementação de rotas CRUD simples de banco de dados.
    * `3 SP`: Tarefa com lógica média (ex: lógica de trim e comparação de arquivos).
    * `5 SP`: Complexidade alta (ex: configuração do container de sandbox com Cgroups).
    * `8 SP`: Arquitetura pesada (ex: integração do processamento assíncrono distribuído Celery).
* **Revisão e Retrospectiva Solo (Domingo)**:
  * Analise o que foi concluído.
  * Identifique gargalos técnicos: *"O que me atrasou mais essa semana?"* (ex: depuração do Docker socket, configuração do Celery broker).
  * Documente aprendizados técnicos num arquivo de logs.

---

### 4. Backlog Detalhado do Jira (Epics & User Stories)

Abaixo estão definidos os épicos do projeto com as respectivas histórias de usuário e critérios de aceitação no formato de especificação formal **Gherkin (Dado que... Quando... Então...)**.

#### 🔴 Epic 1: O Núcleo do Julgamento (Core Execution Engine)

##### **Task 1.1: Mecanismo de Compilação Dinâmica (3 SP)**
* **Descrição**: Criar um módulo Python responsável por pegar o código-fonte enviado pelo usuário (C++), salvá-lo temporariamente em disco e compilá-lo usando o compilador do sistema (`g++`).
* **Critérios de Aceitação (Gherkin)**:
  ```gherkin
  Cenário: Compilação de código C++ válido
    Dado um arquivo de código-fonte contendo um programa "Hello World" em C++ válido
    Quando o módulo de compilação for executado
    Então deve gerar um executável binário no diretório temporário
    E retornar código de retorno igual a 0

  Cenário: Compilação de código C++ inválido (Erro de Sintaxe)
    Dado um arquivo contendo erros de sintaxe (ex: falta de ponto e vírgula)
    Quando o módulo de compilação for executado
    Então não deve gerar um binário
    E deve retornar o erro do compilador detalhado (stderr)
    E marcar o status como "Compilation Error (CE)"
  ```

##### **Task 1.2: Captura de Execução e Tempo Limite (5 SP)**
* **Descrição**: Escrever o runner em Python que executa o código compilado e monitora o tempo de processamento com base no limite configurado (ex: 1000ms), capturando a saída (`stdout`).
* **Critérios de Aceitação (Gherkin)**:
  ```gherkin
  Cenário: Programa responde dentro do limite de tempo
    Dado um binário compilado que demora 100ms para rodar
    Quando o executor rodar o processo com limite de 1000ms
    Então a execução deve ser concluída com sucesso
    E capturar o tempo correto gasto de CPU

  Cenário: Programa entra em loop infinito (Time Limit Exceeded)
    Dado um binário compilado que executa um loop infinito
    Quando o executor rodar o processo com limite de 1000ms
    Então o executor deve matar o processo após 1000ms
    E definir o veredicto como "Time Limit Exceeded (TLE)"
  ```

##### **Task 1.3: Comparador Inteligente de Resultados (2 SP)**
* **Descrição**: Criar a lógica do Judger para comparar a saída gerada pelo programa do usuário com a saída esperada, ignorando espaços em branco e quebras de linha adicionais no final do arquivo (Trimming).
* **Critérios de Aceitação (Gherkin)**:
  ```gherkin
  Cenário: Saídas são logicamente idênticas com formatação diferente
    Dado a saída do usuário contendo "10 \n"
    E a saída esperada contendo "10"
    Quando o Judger comparar as duas strings
    Então o resultado deve ser validado como "Accepted (AC)"

  Cenário: Saídas são logicamente diferentes
    Dado a saída do usuário contendo "9"
    E a saída esperada contendo "10"
    Quando o Judger comparar as duas strings
    Então o resultado deve ser invalidado como "Wrong Answer (WA)"
  ```

---

#### 🟡 Epic 2: Isolamento e Segurança (Sandbox Hardening)

##### **Task 2.1: Dockerização do Worker (3 SP)**
* **Descrição**: Containerizar o Worker e preparar a imagem Docker base que contém o compilador C++ (`g++`), runtime Python3 e utilitários de sistema necessários.
* **Critérios de Aceitação**:
  * O Dockerfile deve usar uma imagem base limpa (ex: `debian:bookworm-slim`).
  * Não deve rodar o container como root. Criar usuário local `sandbox_user`.
  * Reduzir ao máximo o tamanho da imagem final.

##### **Task 2.2: Integração com o `nsjail` (5 SP)**
* **Descrição**: Instalar e configurar o `nsjail` dentro do container docker do Worker para envolver o processo do código do usuário.
* **Critérios de Aceitação (Gherkin)**:
  ```gherkin
  Cenário: Código tenta ler arquivos do sistema host
    Dado um código enviado contendo comando de leitura de "/etc/passwd"
    Quando o código for executado dentro da sandbox nsjail
    Então a leitura deve ser bloqueada ou retornar arquivo não encontrado (devido ao chroot)
    E o sistema deve continuar estável

  Cenário: Código tenta consumir memória excessivamente
    Dado um código que aloca um vetor gigante de RAM continuamente
    Quando executado na sandbox sob a flag de restrição de memória de 64MB
    Então o processo deve ser terminado sumariamente pelo kernel (OOM)
    E reportar status de "Runtime Error (RE)"
  ```

---

#### 🔵 Epic 3: Processamento Assíncrono (Fila de Tarefas)

##### **Task 3.1: Instalação e Orquestração do Celery com Redis (3 SP)**
* **Descrição**: Estabelecer a infraestrutura de fila de mensagens usando Docker Compose com Redis como broker e Celery como runner das tarefas do Worker.
* **Critérios de Aceitação**:
  * O arquivo `docker-compose.yml` deve iniciar o Redis e o Worker Celery.
  * O Celery deve conseguir se registrar no Redis sob a chave correta.
  * A configuração do Celery deve limitar a concorrência (`worker_concurrency=1` por núcleo físico de CPU atribuído) para evitar que execuções concorrentes afetem os tempos de execução umas das outras.

##### **Task 3.2: Definição da Tarefa de Julgamento Assíncrono (5 SP)**
* **Descrição**: Escrever a assinatura e corpo da tarefa assíncrona `@app.task` no Python que recebe o ID da submissão, faz o download do código, executa na sandbox e salva o veredicto final.
* **Critérios de Aceitação**:
  * A chamada ao endpoint de envio não deve bloquear esperando a execução do código do usuário.
  * Se a tarefa falhar por erro interno do worker, deve ser feito o rollback do status da submissão para `Internal Error (IE)`.

---

#### 🟢 Epic 4: API Gateway & Persistência (Web API)

##### **Task 4.1: Modelagem e Criação do Banco de Dados (3 SP)**
* **Descrição**: Criar a modelagem via ORM SQLModel/SQLAlchemy e configurar o Alembic para versionamento de migrações do PostgreSQL.
* **Critérios de Aceitação**:
  * As tabelas `User`, `Problem`, `TestCase` e `Submission` devem ser criadas com relacionamentos e chaves primárias/estrangeiras apropriadas.
  * Deve existir índice na tabela de submissões por `user_id` e `problem_id` para otimização de consultas futuras.

##### **Task 4.2: Endpoints de CRUD e Envio de Códigos (5 SP)**
* **Descrição**: Implementar rotas FastAPI: `POST /problems` (para gerentes criarem problemas), `POST /submissions` (para submissão de código) e `GET /submissions/{id}` (para consulta de resultados).
* **Critérios de Aceitação**:
  * Rota `/submissions` deve validar se a linguagem enviada é suportada.
  * Rota `/submissions` deve responder em menos de 100ms e enfileirar a tarefa no Celery.
  * Rota `/submissions/{id}` deve retornar dados corretos de tempo consumido, memória consumida e status.

---

### 5. Estratégia de Versionamento, CI/CD e Qualidade de Código

#### 5.1. Fluxo Git (Trunk-Based Development com Feature Flags / Pull Requests)

Adotaremos um fluxo profissional onde a ramificação do código permanece limpa e auditável:

```
main ───────────────────────────────────[ Release v1.0 ]
       \                               / (Pull Request + CI)
        feat/runner-core ──────────────
```

1. **Nomes de Branches**:
   * Funcionalidades novas: `feat/nome-da-feature` (ex: `feat/nsjail-integration`).
   * Correções de Bugs: `fix/nome-do-bug` (ex: `fix/trim-spaces-judger`).
   * Configurações ou Refatorações: `chore/nome-da-tarefa` (ex: `chore/add-alembic-migrations`).
2. **Ciclo de Pull Request (PR)**:
   * Ao completar uma Task, crie um Pull Request para a `main`.
   * Descreva de forma detalhada o comportamento técnico alterado.
   * Não mesclar sem que a pipeline de CI de testes automatizados passe com sucesso.

#### 5.2. Verificação Automática (Pre-commit Hooks)
Configure o utilitário `pre-commit` no projeto para rodar antes de qualquer commit na máquina local para garantir a qualidade de código:

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.4.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
  - repo: https://github.com/psf/black
    rev: 23.3.0
    hooks:
      - id: black
  - repo: https://github.com/pycqa/flake8
    rev: 6.0.0
    hooks:
      - id: flake8
        args: [--max-line-length=100]
```

#### 5.3. Integração Contínua (CI) com GitHub Actions
Toda vez que um Pull Request for aberto ou atualizado, a seguinte pipeline do GitHub Actions deve ser acionada automaticamente para rodar a suite de testes e formatadores:

```yaml
# .github/workflows/ci.yml
name: CI Pipeline

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  test-and-lint:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout Code
        uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-url: '3.11'
          cache: 'pip'

      - name: Install Dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements-dev.txt

      - name: Run Black formatter check
        run: black --check .

      - name: Run Flake8 linter
        run: flake8 .

      - name: Run Unit Tests
        run: pytest tests/
```

---

### 6. Como Proceder: Guia de Implementação Passo a Passo

Siga esta sequência estruturada para construir o motor do zero sem se perder na complexidade:

#### 6.1. Estrutura de Pastas do Projeto Recomendada

```
projeto-execution-engine/
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── docker-compose.yml
├── requirements.txt
├── requirements-dev.txt
│
├── api/                   # Aplicação FastAPI
│   ├── __init__.py
│   ├── main.py            # Inicialização e Rotas
│   ├── database.py        # Config do Postgres (SQLAlchemy)
│   ├── models.py          # Modelos de Dados (SQLModel)
│   └── schemas.py         # Schemas de Request/Response
│
├── worker/                # Celery Workers
│   ├── __init__.py
│   ├── celery_app.py      # Config Celery
│   ├── tasks.py           # Tarefas do Celery
│   ├── runner.py          # Script de Compilação/Execução
│   └── sandbox/           # Configurações do nsjail/cgroups
│       ├── nsjail.cfg
│       └── Dockerfile.worker
│
└── tests/                 # Testes unitários e de integração
    ├── __init__.py
    ├── test_runner.py
    └── test_api.py
```

---

#### 6.2. Detalhes Práticos de Código e Scripts de Execução

A seguir, são providos os esboços iniciais essenciais para o início de cada fase.

##### **Fase 1: O Script do Runner (`worker/runner.py`)**
Escreva uma lógica pura em Python usando `subprocess` para verificar a compilação localmente antes de encapsular no Docker:

```python
# worker/runner.py
import subprocess
import time
import os

def compile_cpp(source_file: str, output_bin: str):
    cmd = ["g++", "-O3", source_file, "-o", output_bin]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise CompilationError(result.stderr)
    return output_bin

def run_binary(bin_path: str, input_data: str, timeout_ms: int):
    start_time = time.perf_counter()
    try:
        proc = subprocess.Popen(
            [bin_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        # Passa os inputs e gerencia o timeout de execução
        stdout, stderr = proc.communicate(input=input_data, timeout=timeout_ms / 1000.0)
        end_time = time.perf_counter()
        
        execution_time_ms = int((end_time - start_time) * 1000)
        return proc.returncode, stdout, stderr, execution_time_ms
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        return -1, stdout, stderr, timeout_ms

class CompilationError(Exception):
    pass
```

##### **Fase 2: A Imagem de Sandbox do Docker (`worker/sandbox/Dockerfile.worker`)**
Construa uma imagem baseada em Ubuntu que configure o `nsjail` compilado diretamente da fonte ou instalando dependências empacotadas.

```dockerfile
# worker/sandbox/Dockerfile.worker
FROM ubuntu:22.04

# Evita perguntas interativas durante a instalação do apt
ENV DEBIAN_FRONTEND=noninteractive

# Instala ferramentas básicas, compiladores e dependências do nsjail
RUN apt-get update && apt-get install -y \
    build-essential \
    g++ \
    gcc \
    python3 \
    python3-pip \
    git \
    autoconf \
    bison \
    flex \
    libtool \
    make \
    pkg-config \
    libnl-route-3-dev \
    libprotobuf-dev \
    protobuf-compiler \
    && rm -rf /var/lib/apt/lists/*

# Compila o nsjail a partir do repositório da Google
RUN git clone https://github.com/google/nsjail.git /opt/nsjail && \
    cd /opt/nsjail && \
    make && \
    cp nsjail /usr/bin/nsjail

# Configura o diretório de execução para o Celery Worker
WORKDIR /app
COPY requirements.txt /app/
RUN pip3 install --no-cache-dir -r requirements.txt

# Adiciona o código do worker
COPY . /app/

# Roda o Celery como usuário sem privilégios extras
CMD ["celery", "-A", "worker.celery_app", "worker", "--loglevel=info"]
```

##### **Fase 3: O Docker Compose Centralizador (`docker-compose.yml`)**
O ambiente de desenvolvimento local completo pode ser levantado usando o seguinte esqueleto:

```yaml
version: '3.8'

services:
  db:
    image: postgres:15-alpine
    container_name: judge_postgres
    environment:
      POSTGRES_USER: judge_user
      POSTGRES_PASSWORD: judge_password
      POSTGRES_DB: judge_db
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    container_name: judge_redis
    ports:
      - "6379:6379"

  api:
    build:
      context: .
      dockerfile: ./api/Dockerfile
    container_name: judge_api
    command: uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
    ports:
      - "8000:8000"
    depends_on:
      - db
      - redis
    environment:
      - DATABASE_URL=postgresql://judge_user:judge_password@db:5432/judge_db
      - REDIS_URL=redis://redis:6379/0

  worker:
    build:
      context: .
      dockerfile: ./worker/sandbox/Dockerfile.worker
    container_name: judge_worker
    privileged: true # Nsjail precisa de privilégio para usar syscalls de namespace como pivot_root
    depends_on:
      - redis
      - db
    environment:
      - DATABASE_URL=postgresql://judge_user:judge_password@db:5432/judge_db
      - REDIS_URL=redis://redis:6379/0
    volumes:
      - /sys/fs/cgroup:/sys/fs/cgroup # Mapeamento necessário para nsjail gerenciar cgroups

volumes:
  postgres_data:
```

---

### 7. Vetores de Ataque e Medidas de Mitigação (Segurança da Informação)

Submeter códigos em um servidor expõe a infraestrutura a perigos reais de invasão. Abaixo estão listados os vetores comuns de ataque e como o sistema se defende deles:

| Vetor de Ataque | Mecanismo do Ataque | Estratégia de Mitigação |
|-----------------|---------------------|--------------------------|
| **Fork Bomb** | Código executa infinitas chamadas de `fork()` (ex: `while(1) { fork(); }`), esgotando a tabela de PIDs do sistema operacional. | O `nsjail` limita a contagem de processos paralelos via cgroups (`--cgroup_pids_max 10`). Qualquer tentativa de criação excessiva de subprocessos é bloqueada e o programa original falha por estouro de limite. |
| **Estouro de RAM** | Código realiza alocações infinitas na heap (ex: alocar buffers enormes consecutivamente), derrubando os serviços do host. | O `nsjail` limita o consumo físico de memória através do kernel do Linux (`--cgroup_mem_max 67108864` (64MB)). O Kernel envia o sinal `SIGKILL` quando o limite é atingido. |
| **Acesso a Arquivos** | Código tenta ler arquivos como chaves SSH, arquivos do banco ou senhas do sistema usando caminhos absolutos como `/etc/passwd`. | O `nsjail` monta um sistema de arquivos isolado e temporário do tipo read-only em memória (`chroot`), tornando o executável cego para quaisquer diretórios ou arquivos reais da máquina física. |
| **Acesso à Rede / Chamada HTTP** | Código malicioso tenta fazer download de exploits, conectar-se a botnets ou fazer scrap de serviços internos da AWS/GCP. | O namespace de rede é explicitamente desabilitado para o processo do código do usuário no `nsjail` via flag de desativação de rede, impedindo qualquer socket de abrir conexões IP externas. |
| **Escrita em Disco Sem Controle** | Código tenta criar arquivos gigantescos que saturam a capacidade do disco rígido da máquina virtual. | O chroot montado pelo `nsjail` é do tipo **Read-Only** por padrão. Caso o programa precise escrever, ele é direcionado a um diretório temporário `tmpfs` limitado em tamanho na memória RAM do container. |
