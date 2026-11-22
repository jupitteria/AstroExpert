# AstroExpert

O AstroExpert é uma aplicação de ambiente de trabalho desenvolvida em Python com *Tkinter* que reúne um sistema especialista baseado em regras para a classificação indicativa de planetas e exoplanetas, um catálogo de planetas do Sistema Solar, um catálogo de exoplanetas populares com composições e características indicativas, um módulo de análise exploratória de dados (EDA) ligado ao NASA Exoplanet Archive e um sistema de contas, perfis e histórico com *SQLite*.


## Funcionalidades principais
Contas, perfis e histórico (`astroexpert_usuarios.db`): criação de conta com nome de usuário, e-mail e senha (armazenada com *hash* PBKDF2-HMAC-SHA256 e *salt* aleatório), seleção do tipo de perfil (`Empresa`, `Universidade`, `Estudante` ou `Apenas por diversão`), edição de perfil (nome de usuário, finalidade, instituição/organização, bio e nova senha) e registo automático do histórico de análises por utilizador autenticado.

Sistema especialista de classificação: avalia características como localização, presença de superfície sólida convencional, composição predominante, atmosfera e massa aproximada segundo regras (`R01` a `R08`) e apresenta o resultado e as regras acionadas.

Catálogo do Sistema Solar: apresenta os oito planetas (`Mercúrio`, `Vênus`, `Terra`, `Marte`, `Júpiter`, `Saturno`, `Urano` e `Netuno`) com carregamento automático de imagens locais (`.png`, `.jpg`, `.jpeg` e `.webp`) via `Pillow` ou ilustrações esquemáticas de reserva, permitindo preencher o formulário diretamente para teste.

Catálogo de exoplanetas populares: reúne exemplos como `55 Cancri e`, `TRAPPIST-1 e`, `Kepler-186 f`, `K2-18 b`, `HD 189733 b` e `WASP-121 b`, exibindo composições, descrições e carregamento rápido para o formulário de classificação.

Explorador estatístico de exoplanetas (EDA): consulta em segundo plano a tabela `pscomppars` do NASA Exoplanet Archive (serviço TAP) para exibir totais, estatística descritiva de raio e massa e gráficos de métodos e anos de descoberta.


#Estrutura de ficheiros e pastas

```text
projeto/
├── astroexpert_1_6.py          # Código principal da aplicação
├── astroexpert_usuarios.db     # Gerado automaticamente na primeira execução
└── imagens/                    # (Ou "astroexpert_imagens/") com imagens locais
    ├── jupiter.png
    ├── marte.png
    ├── mercurio.jpg
    ├── netuno.png
    ├── saturno.png
    ├── terra.jpg
    ├── urano.png
    └── venus.png

```
Pré-requisitos e instalação

1. Python 3 (com suporte a `tkinter` e `sqlite3` incluídos na instalação padrão na maioria dos sistemas).


2. Pillow (opcional, recomendado para renderizar as imagens fotográficas dos planetas; sem este pacote, a aplicação utiliza ilustrações desenhadas no `Canvas`):



```bash
pip install pillow

```

Como executar

1. Coloque as imagens dos planetas numa pasta chamada `imagens` (ou `astroexpert_imagens`) junto ao ficheiro do script ou no diretório de trabalho atual.


2. Execute a aplicação no terminal:

```bash
python astroexpert_1_6.py

```

---

## Observações

* A classificação gerada pelo sistema especialista tem fins didáticos e indicativos e não substitui uma análise astronómica observacional completa.


* O módulo de **Explorar dados (EDA)** requer ligação à internet para aceder ao NASA Exoplanet Archive, enquanto o classificador, os catálogos e o banco SQLite funcionam localmente.
