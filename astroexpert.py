import tkinter as tk
from tkinter import ttk, messagebox
import csv
import hashlib
import io
import os
import secrets
import sqlite3
import statistics
import threading

try:
    from PIL import Image, ImageTk
    PIL_DISPONIVEL = True
except ImportError:
    Image = ImageTk = None
    PIL_DISPONIVEL = False

from collections import Counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen


# ASTROEXPERT 1.6

BG = '#071426'
PANEL = '#10243d'
PANEL2 = '#173451'
TEXT = '#f2f7ff'
MUTED = '#b7c9dc'
ACCENT = '#61d5e8'
BUTTON = '#176b87'
SUCCESS = '#8be0b0'
WARNING = '#ffd27d'

TIPOS_PERFIL = [
    'Empresa',
    'Universidade',
    'Estudante',
    'Apenas por diversão',
]

REGRAS = {
    'R01': 'Se o planeta orbita o Sol, sua localização é Sistema Solar.',
    'R02': 'Se orbita uma estrela diferente do Sol, sua localização é Exoplaneta.',
    'R03': 'Superfície sólida + rochas e metais: Planeta Rochoso.',
    'R04': 'Sem superfície convencional + hidrogênio/hélio + atmosfera densa + massa grande: Gigante Gasoso.',
    'R05': 'Sem superfície convencional + materiais voláteis/gelo + atmosfera densa/significativa + massa grande: Gigante de Gelo.',
    'R06': 'Sem superfície convencional + materiais voláteis/gelo + atmosfera densa/significativa + massa pequena/média: Mini-Netuno (indicativo).',
    'R07': 'Superfície sólida + rochas e metais + massa grande: Super-Terra (indicativo).',
    'R08': 'As características informadas não correspondem aos critérios definidos: tipo físico indeterminado.'
}


class BancoUsuarios:
    """Gerencia o banco SQLite de contas, perfis e histórico de análises."""

    def __init__(self, caminho_db):
        self.caminho_db = caminho_db
        self._inicializar_banco()

    def _conectar(self):
        conn = sqlite3.connect(self.caminho_db)
        conn.row_factory = sqlite3.Row
        return conn

    def _inicializar_banco(self):
        with self._conectar() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    nome_usuario TEXT NOT NULL,
                    senha_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    tipo_perfil TEXT NOT NULL,
                    instituicao TEXT DEFAULT '',
                    bio TEXT DEFAULT '',
                    criado_em TEXT DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS historico_analises (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER NOT NULL,
                    nome_planeta TEXT DEFAULT '',
                    classificacao TEXT NOT NULL,
                    composicao TEXT NOT NULL,
                    regras TEXT NOT NULL,
                    analisado_em TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
                )
            ''')
            conn.commit()

    @staticmethod
    def _gerar_hash(senha, salt):
        digest = hashlib.pbkdf2_hmac('sha256', senha.encode('utf-8'), salt.encode('utf-8'), 120_000)
        return digest.hex()

    def cadastrar_usuario(self, email, nome_usuario, senha, tipo_perfil, instituicao='', bio=''):
        email_limpo = email.strip().lower()
        usuario_limpo = nome_usuario.strip()
        if not email_limpo or '@' not in email_limpo or '.' not in email_limpo.split('@')[-1]:
            return False, 'Informe um endereço de e-mail válido.'
        if len(usuario_limpo) < 2:
            return False, 'O nome de usuário deve ter pelo menos 2 caracteres.'
        if len(senha) < 6:
            return False, 'A senha deve ter pelo menos 6 caracteres.'
        if tipo_perfil not in TIPOS_PERFIL:
            return False, 'Selecione um tipo de perfil válido.'

        salt = secrets.token_hex(16)
        senha_hash = self._gerar_hash(senha, salt)

        try:
            with self._conectar() as conn:
                cur = conn.execute('''
                    INSERT INTO usuarios (email, nome_usuario, senha_hash, salt, tipo_perfil, instituicao, bio)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (email_limpo, usuario_limpo, senha_hash, salt, tipo_perfil, instituicao.strip(), bio.strip()))
                conn.commit()
                usuario = self.buscar_por_id(cur.lastrowid)
            return True, usuario
        except sqlite3.IntegrityError:
            return False, 'Já existe uma conta cadastrada com este e-mail.'

    def autenticar_usuario(self, email, senha):
        email_limpo = email.strip().lower()
        with self._conectar() as conn:
            row = conn.execute('SELECT * FROM usuarios WHERE email = ?', (email_limpo,)).fetchone()
        if not row:
            return False, 'E-mail ou senha inválidos.'
        hash_informado = self._gerar_hash(senha, row['salt'])
        if not secrets.compare_digest(hash_informado, row['senha_hash']):
            return False, 'E-mail ou senha inválidos.'
        return True, dict(row)

    def buscar_por_id(self, user_id):
        with self._conectar() as conn:
            row = conn.execute('SELECT * FROM usuarios WHERE id = ?', (user_id,)).fetchone()
        return dict(row) if row else None

    def atualizar_perfil(self, user_id, nome_usuario, tipo_perfil, instituicao, bio, nova_senha=''):
        usuario_limpo = nome_usuario.strip()
        if len(usuario_limpo) < 2:
            return False, 'O nome de usuário deve ter pelo menos 2 caracteres.'
        if tipo_perfil not in TIPOS_PERFIL:
            return False, 'Selecione um tipo de perfil válido.'
        if nova_senha and len(nova_senha) < 6:
            return False, 'A nova senha deve ter pelo menos 6 caracteres.'

        with self._conectar() as conn:
            if nova_senha:
                salt = secrets.token_hex(16)
                senha_hash = self._gerar_hash(nova_senha, salt)
                conn.execute('''
                    UPDATE usuarios
                    SET nome_usuario = ?, tipo_perfil = ?, instituicao = ?, bio = ?, senha_hash = ?, salt = ?
                    WHERE id = ?
                ''', (usuario_limpo, tipo_perfil, instituicao.strip(), bio.strip(), senha_hash, salt, user_id))
            else:
                conn.execute('''
                    UPDATE usuarios
                    SET nome_usuario = ?, tipo_perfil = ?, instituicao = ?, bio = ?
                    WHERE id = ?
                ''', (usuario_limpo, tipo_perfil, instituicao.strip(), bio.strip(), user_id))
            conn.commit()

        atualizado = self.buscar_por_id(user_id)
        return True, atualizado

    def registrar_analise(self, user_id, nome_planeta, classificacao, composicao, regras):
        with self._conectar() as conn:
            conn.execute('''
                INSERT INTO historico_analises (usuario_id, nome_planeta, classificacao, composicao, regras)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_id, nome_planeta.strip(), classificacao, composicao, ', '.join(regras)))
            conn.commit()

    def listar_analises(self, user_id, limite=10):
        with self._conectar() as conn:
            rows = conn.execute('''
                SELECT nome_planeta, classificacao, composicao, regras, analisado_em
                FROM historico_analises
                WHERE usuario_id = ?
                ORDER BY id DESC
                LIMIT ?
            ''', (user_id, limite)).fetchall()
        return [dict(r) for r in rows]


def classificar_planeta(dados):
    regras = []
    if dados['localizacao'] == 'Sistema Solar':
        localizacao = 'Sistema Solar'
        regras.append('R01')
    else:
        localizacao = 'Exoplaneta'
        regras.append('R02')

    superficie, composicao = dados['superficie'], dados['composicao']
    atmosfera, massa = dados['atmosfera'], dados['massa']

    if superficie == 'Sim' and composicao == 'Rochas e metais':
        if massa == 'Grande':
            tipo, regra = 'Super-Terra', 'R07'
        else:
            tipo, regra = 'Planeta Rochoso', 'R03'
    elif (superficie == 'Não' and composicao == 'Hidrogênio e hélio'
          and atmosfera == 'Densa' and massa == 'Grande'):
        tipo, regra = 'Gigante Gasoso', 'R04'
    elif (superficie == 'Não' and composicao == 'Materiais voláteis/gelo'
          and atmosfera in ('Densa', 'Significativa') and massa == 'Grande'):
        tipo, regra = 'Gigante de Gelo', 'R05'
    elif (superficie == 'Não' and composicao == 'Materiais voláteis/gelo'
          and atmosfera in ('Densa', 'Significativa') and massa in ('Pequena', 'Média')):
        tipo, regra = 'Mini-Netuno', 'R06'
    else:
        tipo, regra = 'Tipo físico indeterminado', 'R08'
    regras.append(regra)
    return {
        'localizacao': localizacao,
        'tipo': tipo,
        'classificacao': f'{localizacao} - {tipo}',
        'regras': regras,
        'dados': dict(dados)
    }


# Catálogo demonstrativo dos oito planetas do Sistema Solar.
CATALOGO_PLANETAS = [
    {
        "nome": "Mercúrio", "tipo": "Planeta Rochoso",
        "descricao": "Mundo rochoso, pequeno e muito próximo do Sol.",
        "imagem": "mercurio",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Sim",
                  "composicao": "Rochas e metais", "atmosfera": "Ausente", "massa": "Pequena"}
    },
    {
        "nome": "Vênus", "tipo": "Planeta Rochoso",
        "descricao": "Planeta rochoso com atmosfera extremamente densa.",
        "imagem": "venus",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Sim",
                  "composicao": "Rochas e metais", "atmosfera": "Densa", "massa": "Pequena"}
    },
    {
        "nome": "Terra", "tipo": "Planeta Rochoso",
        "descricao": "Planeta rochoso com água líquida na superfície.",
        "imagem": "terra",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Sim",
                  "composicao": "Rochas e metais", "atmosfera": "Densa", "massa": "Média"}
    },
    {
        "nome": "Marte", "tipo": "Planeta Rochoso",
        "descricao": "Mundo rochoso conhecido por sua coloração avermelhada.",
        "imagem": "marte",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Sim",
                  "composicao": "Rochas e metais", "atmosfera": "Fina", "massa": "Pequena"}
    },
    {
        "nome": "Júpiter", "tipo": "Gigante Gasoso",
        "descricao": "O maior planeta do Sistema Solar, rico em hidrogênio e hélio.",
        "imagem": "jupiter",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Não",
                  "composicao": "Hidrogênio e hélio", "atmosfera": "Densa", "massa": "Grande"}
    },
    {
        "nome": "Saturno", "tipo": "Gigante Gasoso",
        "descricao": "Gigante gasoso conhecido por seu amplo sistema de anéis.",
        "imagem": "saturno",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Não",
                  "composicao": "Hidrogênio e hélio", "atmosfera": "Densa", "massa": "Grande"}
    },
    {
        "nome": "Urano", "tipo": "Gigante de Gelo",
        "descricao": "Gigante de gelo com atmosfera rica em compostos voláteis.",
        "imagem": "urano",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Não",
                  "composicao": "Materiais voláteis/gelo", "atmosfera": "Densa", "massa": "Grande"}
    },
    {
        "nome": "Netuno", "tipo": "Gigante de Gelo",
        "descricao": "Gigante de gelo distante, com atmosfera dinâmica.",
        "imagem": "netuno",
        "dados": {"localizacao": "Sistema Solar", "superficie": "Não",
                  "composicao": "Materiais voláteis/gelo", "atmosfera": "Densa", "massa": "Grande"}
    },
]

# Catálogo de exoplanetas populares e suas composições / características indicativas.
CATALOGO_EXOPLANETAS = [
    {
        "nome": "55 Cancri e",
        "tipo": "Super-Terra (indicativo)",
        "composicao_detalhada": "Rochas, silicatos/metais e envelopes voláteis/atmosféricos em estudo.",
        "descricao": "Super-Terra ultrarrápida (órbita ~0,7 dia) em torno de estrela tipo K.",
        "ilustracao": "super",
        "dados": {"localizacao": "Fora do Sistema Solar", "superficie": "Sim",
                  "composicao": "Rochas e metais", "atmosfera": "Significativa", "massa": "Grande"}
    },
    {
        "nome": "TRAPPIST-1 e",
        "tipo": "Planeta Rochoso",
        "composicao_detalhada": "Mundo terrestre rochoso de densidade compatível com núcleo metálico/rochoso.",
        "descricao": "Exoplaneta rochoso na zona habitável da estrela anã ultrafria TRAPPIST-1.",
        "ilustracao": "terra",
        "dados": {"localizacao": "Fora do Sistema Solar", "superficie": "Sim",
                  "composicao": "Rochas e metais", "atmosfera": "Fina", "massa": "Pequena"}
    },
    {
        "nome": "Kepler-186 f",
        "tipo": "Super-Terra (indicativo)",
        "composicao_detalhada": "Provável composição rochosa/gelada em estudo na zona habitável.",
        "descricao": "Primeiro planeta de tamanho próximo ao da Terra na zona habitável de outra estrela.",
        "ilustracao": "terra",
        "dados": {"localizacao": "Fora do Sistema Solar", "superficie": "Sim",
                  "composicao": "Rochas e metais", "atmosfera": "Significativa", "massa": "Grande"}
    },
    {
        "nome": "K2-18 b",
        "tipo": "Mini-Netuno (indicativo)",
        "composicao_detalhada": "Atmosfera rica em hidrogênio com detecções de metano (CH4) e CO2 pelo JWST; modelo em debate.",
        "descricao": "Sub-Netuno na zona habitável a ~120 anos-luz, alvo frequente de estudos atmosféricos.",
        "ilustracao": "mini",
        "dados": {"localizacao": "Fora do Sistema Solar", "superficie": "Não",
                  "composicao": "Materiais voláteis/gelo", "atmosfera": "Densa", "massa": "Média"}
    },
    {
        "nome": "HD 189733 b",
        "tipo": "Gigante Gasoso",
        "composicao_detalhada": "Predominância de hidrogênio e hélio, com nuvens de silicatos em atmosfera quente.",
        "descricao": "Júpiter quente próximo à sua estrela, com coloração azulada associada a dispersão/nuvens.",
        "ilustracao": "gasoso",
        "dados": {"localizacao": "Fora do Sistema Solar", "superficie": "Não",
                  "composicao": "Hidrogênio e hélio", "atmosfera": "Densa", "massa": "Grande"}
    },
    {
        "nome": "WASP-121 b",
        "tipo": "Gigante Gasoso",
        "composicao_detalhada": "Envelope rico em hidrogênio e hélio com metais vaporizados em alta atmosfera.",
        "descricao": "Júpiter ultraquente de órbita curta (~1,3 dia) ao redor de estrela tipo F.",
        "ilustracao": "gasoso",
        "dados": {"localizacao": "Fora do Sistema Solar", "superficie": "Não",
                  "composicao": "Hidrogênio e hélio", "atmosfera": "Densa", "massa": "Grande"}
    },
]


class AstroExpertApp:
    def __init__(self, root):
        self.root = root
        root.title('AstroExpert | Classificação de Planetas')
        root.geometry('1040x760')
        root.minsize(900, 680)
        root.configure(bg=BG)

        self.campos = {}
        self.resultado = None
        self.imagens_cache = {}
        self.usuario_atual = None

        self.diretorio_base = os.path.dirname(os.path.abspath(__file__))
        self.banco_usuarios = BancoUsuarios(os.path.join(self.diretorio_base, 'astroexpert_usuarios.db'))

        # Procura as imagens em locais comuns, inclusive no pacote extraído.
        candidatos_imagens = [
            os.path.join(self.diretorio_base, 'imagens'),
            os.path.join(self.diretorio_base, 'astroexpert_imagens'),
            os.path.join(os.getcwd(), 'imagens'),
            os.path.join(os.getcwd(), 'astroexpert_imagens'),
        ]
        self.diretorio_imagens = next(
            (pasta for pasta in candidatos_imagens
             if os.path.isdir(pasta) and self._encontrar_arquivo_imagem(pasta, 'jupiter') is not None),
            candidatos_imagens[0]
        )

        self.container = tk.Frame(root, bg=BG)
        self.container.pack(fill='both', expand=True)

        style = ttk.Style()
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass
        style.configure('Astro.TCombobox', padding=7, font=('Arial', 11))

        self.mostrar_introducao()

    @staticmethod
    def _encontrar_arquivo_imagem(pasta, nome_base):
        mapa_acentos = str.maketrans('áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇ', 'aaaaeeiooouucAAAAEEIOOOUUC')
        limpo = nome_base.lower().translate(mapa_acentos)
        for ext in ('.png', '.jpg', '.jpeg', '.webp'):
            candidato = os.path.join(pasta, limpo + ext)
            if os.path.isfile(candidato):
                return candidato
        return None

    def limpar_tela(self):
        for widget in self.container.winfo_children():
            widget.destroy()

    def cabecalho(self, subtitulo):
        f = tk.Frame(self.container, bg=BG)
        f.pack(fill='x', padx=34, pady=(18, 10))

        topo = tk.Frame(f, bg=BG)
        topo.pack(fill='x')

        esq = tk.Frame(topo, bg=BG)
        esq.pack(side='left', fill='x', expand=True)
        tk.Label(esq, text='ASTROEXPERT', bg=BG, fg=TEXT,
                 font=('Arial', 22, 'bold')).pack(anchor='w')
        tk.Label(esq, text=subtitulo, bg=BG, fg=ACCENT,
                 font=('Arial', 10)).pack(anchor='w', pady=(3, 0))

        dir_box = tk.Frame(topo, bg=PANEL, padx=12, pady=8,
                           highlightthickness=1, highlightbackground='#244663')
        dir_box.pack(side='right')

        if self.usuario_atual:
            info = f"@{self.usuario_atual['nome_usuario']} • {self.usuario_atual['tipo_perfil']}"
            tk.Label(dir_box, text=info, bg=PANEL, fg=SUCCESS,
                     font=('Arial', 9, 'bold')).pack(side='left', padx=(0, 8))
            tk.Button(dir_box, text='MEU PERFIL', command=self.mostrar_perfil,
                      bg=BUTTON, fg=TEXT, relief='flat', bd=0,
                      font=('Arial', 8, 'bold'), padx=8, pady=4,
                      cursor='hand2').pack(side='left', padx=(0, 5))
            tk.Button(dir_box, text='SAIR', command=self.sair_conta,
                      bg=PANEL2, fg=MUTED, relief='flat', bd=0,
                      font=('Arial', 8, 'bold'), padx=8, pady=4,
                      cursor='hand2').pack(side='left')
        else:
            tk.Label(dir_box, text='Visitante', bg=PANEL, fg=MUTED,
                     font=('Arial', 9)).pack(side='left', padx=(0, 8))
            tk.Button(dir_box, text='ENTRAR / CRIAR CONTA',
                      command=lambda: self.mostrar_conta('login'),
                      bg=BUTTON, fg=TEXT, relief='flat', bd=0,
                      font=('Arial', 8, 'bold'), padx=10, pady=5,
                      cursor='hand2').pack(side='left')

    def botao(self, pai, texto, comando, destaque=True, largura=18):
        return tk.Button(pai, text=texto, command=comando, width=largura,
                         bg=BUTTON if destaque else PANEL2, fg=TEXT,
                         activebackground='#2187a5', activeforeground='white',
                         relief='flat', bd=0, font=('Arial', 10, 'bold'),
                         padx=12, pady=10, cursor='hand2')

    def sair_conta(self):
        self.usuario_atual = None
        messagebox.showinfo('Sessão encerrada', 'Você saiu da sua conta.')
        self.mostrar_introducao()

    # ------------------------------------------------------------
    # MÓDULO DE CONTA, CADASTRO, PERFIL E HISTÓRICO
    # ------------------------------------------------------------
    def mostrar_conta(self, modo='login'):
        self.limpar_tela()
        sub = 'Entre na sua conta ou crie um novo perfil' if modo == 'login' else 'Crie sua conta no AstroExpert'
        self.cabecalho(sub)

        wrapper = tk.Frame(self.container, bg=BG)
        wrapper.pack(fill='both', expand=True, padx=80, pady=10)

        abas = tk.Frame(wrapper, bg=BG)
        abas.pack(fill='x', pady=(0, 12))
        self.botao(abas, 'ENTRAR NA CONTA', lambda: self.mostrar_conta('login'),
                   destaque=(modo == 'login'), largura=20).pack(side='left', padx=(0, 8))
        self.botao(abas, 'CRIAR CONTA', lambda: self.mostrar_conta('cadastro'),
                   destaque=(modo == 'cadastro'), largura=20).pack(side='left')

        card = tk.Frame(wrapper, bg=PANEL, padx=26, pady=20,
                        highlightthickness=1, highlightbackground='#244663')
        card.pack(fill='both', expand=True)

        if modo == 'login':
            tk.Label(card, text='Acessar conta existente', bg=PANEL, fg=TEXT,
                     font=('Arial', 17, 'bold')).pack(anchor='w', pady=(0, 12))

            tk.Label(card, text='E-mail', bg=PANEL, fg=TEXT,
                     font=('Arial', 10, 'bold')).pack(anchor='w', pady=(4, 2))
            entry_email = tk.Entry(card, font=('Arial', 11), relief='flat')
            entry_email.pack(fill='x', ipady=6, pady=(0, 10))

            tk.Label(card, text='Senha', bg=PANEL, fg=TEXT,
                     font=('Arial', 10, 'bold')).pack(anchor='w', pady=(4, 2))
            entry_senha = tk.Entry(card, font=('Arial', 11), relief='flat', show='•')
            entry_senha.pack(fill='x', ipady=6, pady=(0, 16))

            def submeter_login():
                ok, res = self.banco_usuarios.autenticar_usuario(entry_email.get(), entry_senha.get())
                if not ok:
                    messagebox.showwarning('Falha ao entrar', res)
                    return
                self.usuario_atual = res
                messagebox.showinfo('Bem-vindo!', f"Olá, {res['nome_usuario']}! Perfil: {res['tipo_perfil']}.")
                self.mostrar_introducao()

            self.botao(card, 'ENTRAR  →', submeter_login, True, 20).pack(anchor='w')
        else:
            tk.Label(card, text='Criar nova conta', bg=PANEL, fg=TEXT,
                     font=('Arial', 17, 'bold')).pack(anchor='w', pady=(0, 10))

            def campo_texto(rotulo, senha=False, pady_baixo=8):
                tk.Label(card, text=rotulo, bg=PANEL, fg=TEXT,
                         font=('Arial', 9, 'bold')).pack(anchor='w', pady=(2, 2))
                ent = tk.Entry(card, font=('Arial', 10), relief='flat', show='•' if senha else '')
                ent.pack(fill='x', ipady=5, pady=(0, pady_baixo))
                return ent

            entry_usuario = campo_texto('Nome de usuário *')
            entry_email = campo_texto('E-mail *')

            tk.Label(card, text='Como você utilizará o AstroExpert? *', bg=PANEL, fg=TEXT,
                     font=('Arial', 9, 'bold')).pack(anchor='w', pady=(2, 2))
            combo_tipo = ttk.Combobox(card, values=TIPOS_PERFIL, state='readonly', style='Astro.TCombobox')
            combo_tipo.set(TIPOS_PERFIL[2])
            combo_tipo.pack(fill='x', pady=(0, 8))

            entry_instituicao = campo_texto('Empresa / Universidade / Observação (opcional)')
            entry_senha = campo_texto('Senha (mínimo 6 caracteres) *', senha=True)
            entry_confirma = campo_texto('Confirmar senha *', senha=True, pady_baixo=14)

            def submeter_cadastro():
                if entry_senha.get() != entry_confirma.get():
                    messagebox.showwarning('Senhas diferentes', 'A confirmação de senha não coincide.')
                    return
                ok, res = self.banco_usuarios.cadastrar_usuario(
                    email=entry_email.get(),
                    nome_usuario=entry_usuario.get(),
                    senha=entry_senha.get(),
                    tipo_perfil=combo_tipo.get(),
                    instituicao=entry_instituicao.get()
                )
                if not ok:
                    messagebox.showwarning('Erro no cadastro', res)
                    return
                self.usuario_atual = res
                messagebox.showinfo('Conta criada', f"Conta criada com sucesso para {res['nome_usuario']}!")
                self.mostrar_introducao()

            self.botao(card, 'CONCLUIR CADASTRO  →', submeter_cadastro, True, 24).pack(anchor='w')

        rodape = tk.Frame(self.container, bg=BG)
        rodape.pack(fill='x', padx=80, pady=(0, 18))
        self.botao(rodape, '← VOLTAR AO INÍCIO', self.mostrar_introducao, False, 20).pack(side='left')

    def mostrar_perfil(self):
        if not self.usuario_atual:
            self.mostrar_conta('login')
            return

        atual = self.banco_usuarios.buscar_por_id(self.usuario_atual['id']) or self.usuario_atual
        self.usuario_atual = atual
        analises = self.banco_usuarios.listar_analises(atual['id'], limite=8)

        self.limpar_tela()
        self.cabecalho('Meu perfil | Personalize suas informações e veja seu histórico')

        main = tk.Frame(self.container, bg=BG)
        main.pack(fill='both', expand=True, padx=44, pady=8)

        colunas = tk.Frame(main, bg=BG)
        colunas.pack(fill='both', expand=True)

        card = tk.Frame(colunas, bg=PANEL, padx=20, pady=14,
                        highlightthickness=1, highlightbackground='#244663')
        card.pack(side='left', fill='both', expand=True, padx=(0, 10))

        tk.Label(card, text='Melhorar perfil do usuário', bg=PANEL, fg=TEXT,
                 font=('Arial', 16, 'bold')).pack(anchor='w')
        tk.Label(card, text=f"E-mail: {atual['email']}", bg=PANEL, fg=ACCENT,
                 font=('Arial', 9, 'bold')).pack(anchor='w', pady=(2, 10))

        tk.Label(card, text='Nome de usuário', bg=PANEL, fg=TEXT,
                 font=('Arial', 9, 'bold')).pack(anchor='w')
        entry_usuario = tk.Entry(card, font=('Arial', 10), relief='flat')
        entry_usuario.insert(0, atual['nome_usuario'])
        entry_usuario.pack(fill='x', ipady=4, pady=(2, 6))

        tk.Label(card, text='Tipo de conta / finalidade', bg=PANEL, fg=TEXT,
                 font=('Arial', 9, 'bold')).pack(anchor='w')
        combo_tipo = ttk.Combobox(card, values=TIPOS_PERFIL, state='readonly', style='Astro.TCombobox')
        combo_tipo.set(atual['tipo_perfil'] if atual['tipo_perfil'] in TIPOS_PERFIL else TIPOS_PERFIL[3])
        combo_tipo.pack(fill='x', pady=(2, 6))

        tk.Label(card, text='Empresa, universidade ou grupo de estudo', bg=PANEL, fg=TEXT,
                 font=('Arial', 9, 'bold')).pack(anchor='w')
        entry_inst = tk.Entry(card, font=('Arial', 10), relief='flat')
        entry_inst.insert(0, atual.get('instituicao') or '')
        entry_inst.pack(fill='x', ipady=4, pady=(2, 6))

        tk.Label(card, text='Bio / interesses em astronomia', bg=PANEL, fg=TEXT,
                 font=('Arial', 9, 'bold')).pack(anchor='w')
        entry_bio = tk.Entry(card, font=('Arial', 10), relief='flat')
        entry_bio.insert(0, atual.get('bio') or '')
        entry_bio.pack(fill='x', ipady=4, pady=(2, 6))

        tk.Label(card, text='Nova senha (opcional)', bg=PANEL, fg=TEXT,
                 font=('Arial', 9, 'bold')).pack(anchor='w')
        entry_nova_senha = tk.Entry(card, font=('Arial', 10), relief='flat', show='•')
        entry_nova_senha.pack(fill='x', ipady=4, pady=(2, 10))

        def salvar_melhorias():
            ok, res = self.banco_usuarios.atualizar_perfil(
                user_id=atual['id'],
                nome_usuario=entry_usuario.get(),
                tipo_perfil=combo_tipo.get(),
                instituicao=entry_inst.get(),
                bio=entry_bio.get(),
                nova_senha=entry_nova_senha.get()
            )
            if not ok:
                messagebox.showwarning('Atenção', res)
                return
            self.usuario_atual = res
            messagebox.showinfo('Perfil atualizado', 'Suas informações de perfil foram salvas!')
            self.mostrar_perfil()

        self.botao(card, 'SALVAR MELHORIAS', salvar_melhorias, True, 20).pack(anchor='w')

        hist_box = tk.LabelFrame(colunas, text='Histórico recente de análises', bg=PANEL,
                                 fg=ACCENT, font=('Arial', 10, 'bold'), padx=14, pady=12)
        hist_box.pack(side='right', fill='both', expand=True, padx=(10, 0))

        if not analises:
            tk.Label(hist_box, text='Nenhuma análise registrada nesta conta ainda.\nFaça uma classificação para salvar aqui.',
                     bg=PANEL, fg=MUTED, font=('Arial', 9), justify='left').pack(anchor='w', pady=8)
        else:
            for item in analises:
                bloco = tk.Frame(hist_box, bg=PANEL2, padx=10, pady=7)
                bloco.pack(fill='x', pady=4)
                titulo = item['nome_planeta'] if item['nome_planeta'] else 'Mundo sem nome'
                tk.Label(bloco, text=f"{titulo} — {item['classificacao']}", bg=PANEL2, fg=TEXT,
                         font=('Arial', 9, 'bold'), anchor='w').pack(fill='x')
                tk.Label(bloco, text=f"Composição: {item['composicao']} | Regras: {item['regras']}",
                         bg=PANEL2, fg=MUTED, font=('Arial', 8), anchor='w').pack(fill='x')

        rodape = tk.Frame(main, bg=BG)
        rodape.pack(fill='x', pady=12)
        self.botao(rodape, '← VOLTAR AO INÍCIO', self.mostrar_introducao, False, 20).pack(side='left')

    # ------------------------------------------------------------
    # IMAGENS E ILUSTRAÇÕES
    # ------------------------------------------------------------
    def carregar_imagem_planeta(self, nome, tamanho=(180, 112)):
        """Carrega imagem local do planeta (.png/.jpg); retorna None se faltar arquivo ou Pillow."""
        if not PIL_DISPONIVEL:
            return None
        caminho = self._encontrar_arquivo_imagem(self.diretorio_imagens, nome)
        if not caminho:
            return None
        nome_arquivo = os.path.basename(caminho)
        chave = (nome_arquivo, tamanho)
        if chave not in self.imagens_cache:
            try:
                with Image.open(caminho) as original:
                    imagem = original.convert('RGB')
                    imagem.thumbnail(tamanho, Image.Resampling.LANCZOS)
                    fundo = Image.new('RGB', tamanho, PANEL)
                    x = (tamanho[0] - imagem.width) // 2
                    y = (tamanho[1] - imagem.height) // 2
                    fundo.paste(imagem, (x, y))
                    self.imagens_cache[chave] = ImageTk.PhotoImage(fundo)
            except (OSError, ValueError):
                return None
        return self.imagens_cache[chave]

    def ilustracao(self, canvas, tipo='terra'):
        canvas.delete('all')
        w = int(canvas.winfo_width() or int(canvas['width']))
        h = int(canvas.winfo_height() or int(canvas['height']))
        canvas.configure(bg=PANEL)
        for x, y, r in [(24, 22, 2), (68, 52, 1), (120, 25, 2), (190, 45, 1),
                        (260, 20, 2), (315, 58, 1), (42, 135, 1), (300, 145, 2),
                        (230, 175, 1), (130, 165, 2)]:
            canvas.create_oval(x - r, y - r, x + r, y + r, fill='#e8f4ff', outline='')
        colors = {
            'terra': ('#287fbd', '#54bd8a'),
            'rochoso': ('#a96f58', '#d5a47a'),
            'super': ('#a86bca', '#e5b4f1'),
            'gasoso': ('#d69b54', '#f3d18a'),
            'gelo': ('#6cb9d4', '#d6f4ff'),
            'mini': ('#7797c9', '#c5d9f4'),
            'indeterminado': ('#7b8499', '#c2c8d4')
        }
        base, detail = colors.get(tipo, colors['terra'])
        cx, cy = w * .52, h * .51
        radius = min(w, h) * .28
        if tipo in ('gasoso', 'gelo', 'mini'):
            canvas.create_oval(cx - radius * 1.65, cy - radius * .34, cx + radius * 1.65,
                               cy + radius * .34, outline='#c8d7e8', width=5)
        canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                           fill=base, outline='#d9efff', width=2)
        canvas.create_arc(cx - radius * .83, cy - radius * .8, cx + radius * .83,
                          cy + radius * .8, start=205, extent=125, style='arc',
                          outline=detail, width=8)
        canvas.create_oval(cx - radius * .48, cy - radius * .18, cx - radius * .08,
                           cy + radius * .18, fill=detail, outline='')
        canvas.create_text(w / 2, h - 13, text='ILUSTRAÇÃO ESQUEMÁTICA',
                           fill=MUTED, font=('Arial', 8))

    def ilustracao_catalogo(self, canvas, planeta):
        """Desenha uma miniatura estilizada de cada planeta, sem arquivos externos."""
        canvas.delete('all')
        canvas.configure(bg=PANEL)
        w = int(canvas.winfo_width() or int(canvas['width']))
        h = int(canvas.winfo_height() or int(canvas['height']))
        for x, y, r in [(15, 18, 1), (48, 36, 1), (82, 14, 1), (145, 24, 1),
                        (178, 42, 1), (28, 92, 1), (164, 100, 1)]:
            canvas.create_oval(x - r, y - r, x + r, y + r, fill='#eaf5ff', outline='')
        cx, cy, radius = w / 2, h / 2, min(w, h) * 0.31
        styles = {
            'mercurio': ('#8c929b', '#c8cbd0'),
            'venus': ('#c58a45', '#f0cf91'),
            'terra': ('#287fbd', '#55bd83'),
            'marte': ('#b65337', '#e58a59'),
            'jupiter': ('#c99768', '#f0d2a8'),
            'saturno': ('#d6b66f', '#f3dfad'),
            'urano': ('#75c9d2', '#c7f1f2'),
            'netuno': ('#315da9', '#75a7ed'),
        }
        base, detail = styles.get(planeta, styles['terra'])
        if planeta in ('saturno', 'urano', 'netuno'):
            canvas.create_oval(cx - radius * 1.75, cy - radius * .42,
                               cx + radius * 1.75, cy + radius * .42,
                               outline='#d8d4c4' if planeta == 'saturno' else '#a9dce8',
                               width=5)
        canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                           fill=base, outline='#e4f4ff', width=1)
        if planeta == 'jupiter':
            for offset, width in [(-15, 5), (-3, 7), (13, 5)]:
                canvas.create_arc(cx - radius * .9, cy - radius * .9 + offset,
                                  cx + radius * .9, cy + radius * .9 + offset,
                                  start=190, extent=160, style='arc',
                                  outline=detail, width=width)
            canvas.create_oval(cx + 10, cy + 5, cx + 23, cy + 13, fill='#a95642', outline='')
        elif planeta == 'terra':
            canvas.create_oval(cx - radius * .58, cy - radius * .35, cx - radius * .08, cy + radius * .08,
                               fill=detail, outline='')
            canvas.create_oval(cx + radius * .08, cy - radius * .12, cx + radius * .62, cy + radius * .42,
                               fill=detail, outline='')
        elif planeta == 'marte':
            for dx, dy, rr in [(-12, -7, 4), (10, 9, 5), (2, -17, 3)]:
                canvas.create_oval(cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr,
                                   fill='#7e342b', outline='')
        elif planeta == 'mercurio':
            for dx, dy, rr in [(-12, -8, 4), (10, 7, 5), (1, -16, 3)]:
                canvas.create_oval(cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr,
                                   fill='#666d76', outline='')
        elif planeta == 'venus':
            for offset in [-13, 0, 13]:
                canvas.create_arc(cx - radius * .8, cy - radius * .75 + offset,
                                  cx + radius * .8, cy + radius * .75 + offset,
                                  start=195, extent=145, style='arc',
                                  outline=detail, width=4)
        elif planeta in ('saturno', 'urano', 'netuno'):
            canvas.create_arc(cx - radius * .82, cy - radius * .7, cx + radius * .82,
                              cy + radius * .7, start=205, extent=125, style='arc',
                              outline=detail, width=4)
        canvas.create_text(w / 2, h - 7, text=planeta.upper(),
                           fill=MUTED, font=('Arial', 7, 'bold'))

    # ------------------------------------------------------------
    # CATÁLOGOS (SISTEMA SOLAR E EXOPLANETAS POPULARES)
    # ------------------------------------------------------------
    def mostrar_catalogo(self):
        """Página com os oito planetas e acesso direto ao formulário preenchido."""
        self.limpar_tela()
        self.cabecalho('Catálogo planetário | Planetas do Sistema Solar')
        intro = tk.Frame(self.container, bg=BG)
        intro.pack(fill='x', padx=34, pady=(0, 8))
        tk.Label(intro, text='Conheça os planetas e teste o classificador',
                 bg=BG, fg=TEXT, font=('Arial', 18, 'bold')).pack(anchor='w')
        tk.Label(intro, text=('Selecione um planeta para carregar características demonstrativas '
                              'no formulário do Sistema Especialista.'),
                 bg=BG, fg=MUTED, font=('Arial', 9), wraplength=850,
                 justify='left').pack(anchor='w', pady=(4, 0))

        grade = tk.Frame(self.container, bg=BG)
        grade.pack(fill='both', expand=True, padx=28, pady=6)
        for coluna in range(4):
            grade.grid_columnconfigure(coluna, weight=1, uniform='planetas')
        for indice, planeta in enumerate(CATALOGO_PLANETAS):
            linha, coluna = divmod(indice, 4)
            card = tk.Frame(grade, bg=PANEL, padx=9, pady=8,
                            highlightthickness=1, highlightbackground='#244663')
            card.grid(row=linha, column=coluna, sticky='nsew',
                      padx=6, pady=6)
            foto = self.carregar_imagem_planeta(planeta['imagem'], (180, 112))
            if foto is not None:
                imagem = tk.Label(card, image=foto, bg=PANEL, bd=0)
                imagem.image = foto
                imagem.pack(fill='x', pady=(0, 2))
            else:
                imagem = tk.Canvas(card, width=180, height=112,
                                   bg=PANEL, highlightthickness=0)
                imagem.pack(fill='x')
                self.ilustracao_catalogo(imagem, planeta['imagem'])
            tk.Label(card, text=planeta['nome'], bg=PANEL, fg=TEXT,
                     font=('Arial', 12, 'bold')).pack(pady=(2, 1))
            tk.Label(card, text=planeta['tipo'], bg=PANEL, fg=ACCENT,
                     font=('Arial', 8, 'bold')).pack()
            tk.Label(card, text=planeta['descricao'], bg=PANEL, fg=MUTED,
                     font=('Arial', 8), wraplength=185, height=3,
                     justify='center').pack(pady=(5, 7))
            self.botao(card, 'TESTAR NO SISTEMA',
                       lambda p=planeta: self.usar_planeta_catalogo(p),
                       True, 18).pack(pady=(0, 3))

        footer = tk.Frame(self.container, bg=BG)
        footer.pack(fill='x', padx=34, pady=(2, 16))
        self.botao(footer, '← VOLTAR AO INÍCIO',
                   self.mostrar_introducao, False, 20).pack(side='left')
        self.botao(footer, 'VER EXOPLANETAS  →',
                   self.mostrar_catalogo_exoplanetas, False, 21).pack(side='left', padx=10)

        imagens_encontradas = sum(
            1 for nome in ('mercurio', 'venus', 'terra', 'marte',
                           'jupiter', 'saturno', 'urano', 'netuno')
            if self._encontrar_arquivo_imagem(self.diretorio_imagens, nome) is not None
        )
        if not PIL_DISPONIVEL:
            origem = 'Pillow indisponível (usando ilustrações)'
        else:
            origem = f'{imagens_encontradas}/8 imagens encontradas em: {self.diretorio_imagens}'
        tk.Label(footer, text=origem,
                 bg=BG, fg=MUTED, font=('Arial', 8)).pack(side='right', pady=10)

    def mostrar_catalogo_exoplanetas(self):
        """Catálogo de exoplanetas populares com suas composições."""
        self.limpar_tela()
        self.cabecalho('Catálogo de exoplanetas | Mundos populares e composições')

        intro = tk.Frame(self.container, bg=BG)
        intro.pack(fill='x', padx=34, pady=(0, 8))
        tk.Label(intro, text='Exoplanetas populares e suas composições',
                 bg=BG, fg=TEXT, font=('Arial', 18, 'bold')).pack(anchor='w')
        tk.Label(intro, text=('Exemplos didáticos baseados em observações astronômicas. '
                              'Clique em "TESTAR NO SISTEMA" para preencher o formulário de análise.'),
                 bg=BG, fg=MUTED, font=('Arial', 9), wraplength=880,
                 justify='left').pack(anchor='w', pady=(4, 0))

        grade = tk.Frame(self.container, bg=BG)
        grade.pack(fill='both', expand=True, padx=28, pady=6)
        for col in range(3):
            grade.grid_columnconfigure(col, weight=1, uniform='exo')

        for idx, exo in enumerate(CATALOGO_EXOPLANETAS):
            linha, coluna = divmod(idx, 3)
            card = tk.Frame(grade, bg=PANEL, padx=12, pady=10,
                            highlightthickness=1, highlightbackground='#244663')
            card.grid(row=linha, column=coluna, sticky='nsew', padx=7, pady=7)

            canvas = tk.Canvas(card, width=180, height=96, bg=PANEL, highlightthickness=0)
            canvas.pack(fill='x')
            self.ilustracao(canvas, exo['ilustracao'])

            tk.Label(card, text=exo['nome'], bg=PANEL, fg=TEXT,
                     font=('Arial', 12, 'bold')).pack(anchor='w', pady=(4, 1))
            tk.Label(card, text=exo['tipo'], bg=PANEL, fg=ACCENT,
                     font=('Arial', 8, 'bold')).pack(anchor='w')
            tk.Label(card, text='Composição: ' + exo['composicao_detalhada'],
                     bg=PANEL, fg=SUCCESS, font=('Arial', 8),
                     wraplength=265, justify='left').pack(anchor='w', pady=(4, 2))
            tk.Label(card, text=exo['descricao'], bg=PANEL, fg=MUTED,
                     font=('Arial', 8), wraplength=265, justify='left').pack(anchor='w', pady=(0, 8))

            self.botao(card, 'TESTAR NO SISTEMA',
                       lambda e=exo: self.usar_planeta_catalogo(e),
                       True, 18).pack(anchor='w')

        footer = tk.Frame(self.container, bg=BG)
        footer.pack(fill='x', padx=34, pady=(2, 16))
        self.botao(footer, '← VOLTAR AO INÍCIO', self.mostrar_introducao, False, 20).pack(side='left')
        self.botao(footer, 'SISTEMA SOLAR', self.mostrar_catalogo, False, 18).pack(side='left', padx=10)

    def usar_planeta_catalogo(self, planeta):
        """Preenche o formulário com um exemplo do catálogo para classificação."""
        self.planeta_selecionado = planeta['nome']
        self.dados_preenchidos = planeta['dados']
        self.mostrar_formulario()
        for chave, valor in planeta['dados'].items():
            self.campos[chave].set(valor)
        if hasattr(self, 'campo_nome'):
            self.campo_nome.delete(0, tk.END)
            self.campo_nome.insert(0, planeta['nome'])

    # ------------------------------------------------------------
    # INTRODUÇÃO, FORMULÁRIO E RESULTADO
    # ------------------------------------------------------------
    def mostrar_introducao(self):
        self.limpar_tela()
        self.cabecalho('Sistema especialista para classificação de planetas')
        body = tk.Frame(self.container, bg=BG)
        body.pack(fill='both', expand=True, padx=34, pady=12)
        left = tk.Frame(body, bg=PANEL, padx=24, pady=24)
        left.pack(side='left', fill='both', expand=True, padx=(0, 12))
        tk.Label(left, text='Explore e classifique\nmundos planetários',
                 bg=PANEL, fg=TEXT, font=('Arial', 25, 'bold'),
                 justify='left').pack(anchor='w', pady=(8, 16))
        tk.Label(left, text=('O AstroExpert utiliza regras de conhecimento para analisar '
                 'características informadas e apresentar uma classificação indicativa.'),
                 bg=PANEL, fg=MUTED, font=('Arial', 12), wraplength=470,
                 justify='left').pack(anchor='w', pady=(0, 20))
        tk.Label(left, text='O QUE VOCÊ PODE FAZER', bg=PANEL, fg=ACCENT,
                 font=('Arial', 10, 'bold')).pack(anchor='w', pady=(4, 10))
        for item in [
            'Criar conta e escolher o perfil (Empresa, Universidade, Estudante ou Diversão).',
            'Melhorar o perfil e acompanhar o histórico de análises no banco SQLite.',
            'Explorar o Sistema Solar e exoplanetas populares com suas composições.',
            'Classificar mundos pelas regras do sistema especialista e consultar dados (EDA).'
        ]:
            tk.Label(left, text='•  ' + item, bg=PANEL, fg=TEXT,
                     font=('Arial', 10), wraplength=470, justify='left').pack(anchor='w', pady=5)

        right = tk.Frame(body, bg=PANEL, padx=14, pady=14)
        right.pack(side='right', fill='y')
        art = tk.Canvas(right, width=340, height=300, bg=PANEL, highlightthickness=0)
        art.pack(padx=4, pady=5)
        self.ilustracao(art, 'terra')
        tk.Label(right, text='Da observação à classificação', bg=PANEL,
                 fg=TEXT, font=('Arial', 11, 'bold')).pack(pady=(5, 3))
        tk.Label(right, text='Sistema de apoio didático à classificação.',
                 bg=PANEL, fg=MUTED, font=('Arial', 9)).pack()

        footer = tk.Frame(self.container, bg=BG)
        footer.pack(fill='x', padx=34, pady=(0, 22))
        tk.Label(footer, text='Projeto acadêmico | AstroExpert', bg=BG,
                 fg=MUTED, font=('Arial', 9)).pack(side='left', pady=10)
        self.botao(footer, 'EXPLORAR DADOS (EDA)', self.abrir_analise_dados, False, 20).pack(side='right', padx=(0, 8))
        self.botao(footer, 'EXOPLANETAS', self.mostrar_catalogo_exoplanetas, False, 16).pack(side='right', padx=(0, 8))
        self.botao(footer, 'SISTEMA SOLAR', self.mostrar_catalogo, False, 16).pack(side='right', padx=(0, 8))
        self.botao(footer, 'INICIAR ANÁLISE  →', self.mostrar_formulario, True, 21).pack(side='right', padx=(0, 8))

    def mostrar_formulario(self):
        self.limpar_tela()
        self.cabecalho('Etapa 1 de 2 | Informe as características do planeta')
        main = tk.Frame(self.container, bg=BG)
        main.pack(fill='both', expand=True, padx=70, pady=8)
        tk.Label(main, text='Dados para análise', bg=BG, fg=TEXT,
                 font=('Arial', 19, 'bold')).pack(anchor='w', pady=(0, 5))
        tk.Label(main, text='Selecione uma opção em cada campo. O sistema aplicará as regras da base de conhecimento.',
                 bg=BG, fg=MUTED, font=('Arial', 10), wraplength=760,
                 justify='left').pack(anchor='w', pady=(0, 14))
        panel = tk.Frame(main, bg=PANEL, padx=24, pady=18)
        panel.pack(fill='both', expand=True)
        name_row = tk.Frame(panel, bg=PANEL)
        name_row.pack(fill='x', pady=(0, 8))
        tk.Label(name_row, text='Nome do planeta (opcional)', bg=PANEL,
                 fg=TEXT, font=('Arial', 10, 'bold'), anchor='w').pack(fill='x', pady=(0, 4))
        self.campo_nome = tk.Entry(name_row, font=('Arial', 10), relief='flat')
        self.campo_nome.pack(fill='x', ipady=6)

        fields = [
            ('Onde o planeta está localizado?', 'localizacao', ['Sistema Solar', 'Fora do Sistema Solar']),
            ('O planeta possui superfície sólida convencional?', 'superficie', ['Sim', 'Não']),
            ('Qual é sua composição predominante?', 'composicao', ['Rochas e metais', 'Hidrogênio e hélio', 'Materiais voláteis/gelo']),
            ('Como é sua atmosfera?', 'atmosfera', ['Densa', 'Significativa', 'Fina', 'Ausente']),
            ('Qual é sua massa aproximada?', 'massa', ['Pequena', 'Média', 'Grande'])
        ]
        self.campos = {}
        for question, key, options in fields:
            row = tk.Frame(panel, bg=PANEL)
            row.pack(fill='x', pady=7)
            tk.Label(row, text=question, bg=PANEL, fg=TEXT,
                     font=('Arial', 10, 'bold'), anchor='w').pack(fill='x', pady=(0, 4))
            combo = ttk.Combobox(row, values=options, state='readonly', style='Astro.TCombobox')
            combo.pack(fill='x')
            self.campos[key] = combo

        buttons = tk.Frame(main, bg=BG)
        buttons.pack(fill='x', pady=16)
        self.botao(buttons, '← VOLTAR', self.mostrar_introducao, False, 15).pack(side='left')
        self.botao(buttons, 'LIMPAR CAMPOS', self.limpar_campos, False, 17).pack(side='left', padx=10)
        self.botao(buttons, 'ANALISAR PLANETA  →', self.analisar, True, 23).pack(side='right')

    def limpar_campos(self):
        for field in self.campos.values():
            field.set('')

    def analisar(self):
        for key, field in self.campos.items():
            if not field.get():
                messagebox.showwarning('Dados incompletos', 'Preencha todos os campos antes de realizar a análise.')
                field.focus_set()
                return
        self.resultado = classificar_planeta({k: v.get() for k, v in self.campos.items()})
        self.resultado['nome'] = self.campo_nome.get().strip() if hasattr(self, 'campo_nome') else ''

        if self.usuario_atual:
            self.banco_usuarios.registrar_analise(
                user_id=self.usuario_atual['id'],
                nome_planeta=self.resultado['nome'],
                classificacao=self.resultado['classificacao'],
                composicao=self.resultado['dados']['composicao'],
                regras=self.resultado['regras']
            )

        self.mostrar_resultado()

    def mostrar_resultado(self):
        if not self.resultado:
            self.mostrar_formulario()
            return
        r = self.resultado
        self.limpar_tela()
        self.cabecalho('Etapa 2 de 2 | Resultado gerado pelo sistema especialista')
        content = tk.Frame(self.container, bg=BG)
        content.pack(fill='both', expand=True, padx=38, pady=8)
        top = tk.Frame(content, bg=PANEL, padx=20, pady=16)
        top.pack(fill='x', pady=(0, 12))
        left = tk.Frame(top, bg=PANEL)
        left.pack(side='left', fill='both', expand=True)
        if r.get('nome'):
            tk.Label(left, text='PLANETA ANALISADO: ' + r['nome'],
                     bg=PANEL, fg=MUTED, font=('Arial', 10, 'bold')).pack(anchor='w', pady=(0, 5))
        tk.Label(left, text='CLASSIFICAÇÃO FINAL', bg=PANEL, fg=ACCENT,
                 font=('Arial', 10, 'bold')).pack(anchor='w')
        tk.Label(left, text=r['tipo'], bg=PANEL, fg=TEXT, font=('Arial', 25, 'bold'),
                 wraplength=520, justify='left').pack(anchor='w', pady=(7, 5))
        tk.Label(left, text='Localização: ' + r['localizacao'], bg=PANEL, fg=MUTED,
                 font=('Arial', 11)).pack(anchor='w')
        tk.Label(left, text=r['classificacao'], bg=PANEL, fg=SUCCESS,
                 font=('Arial', 10, 'bold')).pack(anchor='w', pady=(8, 0))

        nome_imagem = next((p['imagem'] for p in CATALOGO_PLANETAS
                            if p['nome'].casefold() == r.get('nome', '').casefold()), None)
        foto_resultado = self.carregar_imagem_planeta(nome_imagem, (220, 180)) if nome_imagem else None
        if foto_resultado is not None:
            art = tk.Label(top, image=foto_resultado, bg=PANEL, bd=0)
            art.image = foto_resultado
            art.pack(side='right', padx=5)
        else:
            art = tk.Canvas(top, width=220, height=180, bg=PANEL, highlightthickness=0)
            art.pack(side='right', padx=5)
            image_key = {
                'Planeta Rochoso': 'rochoso',
                'Super-Terra': 'super',
                'Gigante Gasoso': 'gasoso',
                'Gigante de Gelo': 'gelo',
                'Mini-Netuno': 'mini',
                'Tipo físico indeterminado': 'indeterminado'
            }.get(r['tipo'], 'terra')
            self.ilustracao(art, image_key)

        middle = tk.Frame(content, bg=BG)
        middle.pack(fill='both', expand=True)
        data_box = tk.LabelFrame(middle, text='Características informadas', bg=PANEL, fg=ACCENT,
                               font=('Arial', 10, 'bold'), padx=14, pady=10)
        data_box.pack(side='left', fill='both', expand=True, padx=(0, 8))
        labels = {
            'localizacao': 'Localização',
            'superficie': 'Superfície sólida',
            'composicao': 'Composição',
            'atmosfera': 'Atmosfera',
            'massa': 'Massa aproximada'
        }
        for key, label in labels.items():
            line = tk.Frame(data_box, bg=PANEL)
            line.pack(fill='x', pady=5)
            tk.Label(line, text=label + ':', bg=PANEL, fg=MUTED, font=('Arial', 9),
                     width=19, anchor='w').pack(side='left')
            tk.Label(line, text=r['dados'][key], bg=PANEL, fg=TEXT,
                     font=('Arial', 9, 'bold'), wraplength=210, justify='left', anchor='w').pack(side='left', fill='x', expand=True)

        rules_box = tk.LabelFrame(middle, text='Regras acionadas', bg=PANEL, fg=ACCENT,
                                font=('Arial', 10, 'bold'), padx=14, pady=10)
        rules_box.pack(side='right', fill='both', expand=True, padx=(8, 0))
        for rule in r['regras']:
            tk.Label(rules_box, text=rule + ' | ' + REGRAS[rule], bg=PANEL, fg=TEXT,
                     font=('Arial', 9), wraplength=390, justify='left', anchor='w').pack(fill='x', pady=5)

        note = ('Observação: classificação indicativa baseada nas opções selecionadas. '
                'As categorias simplificam critérios planetários para fins didáticos e '
                'não substituem uma avaliação astronômica baseada em dados observacionais completos.')
        tk.Label(content, text=note, bg=BG, fg=WARNING, font=('Arial', 8),
                 wraplength=880, justify='left').pack(fill='x', pady=(12, 5))

        buttons = tk.Frame(content, bg=BG)
        buttons.pack(fill='x', pady=(8, 0))
        self.botao(buttons, '← EDITAR DADOS', self.mostrar_formulario, False, 17).pack(side='left')
        self.botao(buttons, 'SISTEMA SOLAR', self.mostrar_catalogo, False, 15).pack(side='left', padx=8)
        self.botao(buttons, 'EXOPLANETAS', self.mostrar_catalogo_exoplanetas, False, 15).pack(side='left')
        self.botao(buttons, 'NOVA ANÁLISE', self.nova_analise, True, 17).pack(side='right')

    # ------------------------------------------------------------
    # MÓDULO DE CIÊNCIA DE DADOS (EDA)
    # ------------------------------------------------------------
    def abrir_analise_dados(self):
        win = tk.Toplevel(self.root)
        win.title('AstroExpert | Explorador de Exoplanetas')
        win.geometry('900x650')
        win.configure(bg=BG)
        tk.Label(win, text='Explorador estatístico de exoplanetas',
                 bg=BG, fg=TEXT, font=('Arial', 19, 'bold')).pack(pady=(18, 5))
        tk.Label(win, text='Análise exploratória (EDA) da tabela Planetary Systems Composite Parameters.',
                 bg=BG, fg=MUTED, font=('Arial', 10)).pack(pady=(0, 12))
        status = tk.StringVar(value='Preparando consulta ao NASA Exoplanet Archive...')
        tk.Label(win, textvariable=status, bg=BG, fg=ACCENT,
                 font=('Arial', 9)).pack(fill='x', padx=22)
        area = tk.Frame(win, bg=BG)
        area.pack(fill='both', expand=True, padx=22, pady=12)
        tk.Label(win, text='Fonte: NASA Exoplanet Archive (serviço TAP oficial). Requer conexão com a internet.',
                 bg=BG, fg=MUTED, font=('Arial', 8)).pack(pady=(0, 12))
        tk.Button(win, text='Atualizar dados', command=lambda: self._buscar_eda(win, area, status),
                  bg=BUTTON, fg=TEXT, relief='flat', padx=12, pady=7).pack(pady=(0, 12))
        self._buscar_eda(win, area, status)

    def _buscar_eda(self, win, area, status):
        if not win.winfo_exists():
            return
        for child in area.winfo_children():
            child.destroy()
        tk.Label(area, text='Consultando e preparando os dados...', bg=BG,
                 fg=TEXT, font=('Arial', 11)).pack(expand=True)
        status.set('Consultando NASA Exoplanet Archive...')

        def worker():
            try:
                query = ('select pl_name, discoverymethod, disc_year, pl_rade, pl_bmasse '
                         'from pscomppars where pl_name is not null')
                params = urlencode({'query': query, 'format': 'csv'})
                url = 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync?' + params
                request = Request(url, headers={'User-Agent': 'AstroExpert-Academic-Project/1.2'})
                with urlopen(request, timeout=60) as response:
                    raw = response.read().decode('utf-8-sig')
                rows = list(csv.DictReader(io.StringIO(raw)))
                records = []
                for row in rows:
                    name = (row.get('pl_name') or '').strip()
                    if not name:
                        continue
                    try:
                        year = int(float(row.get('disc_year'))) if row.get('disc_year') else None
                    except (TypeError, ValueError):
                        year = None

                    def number(field):
                        try:
                            value = float(row.get(field))
                            return value if value == value else None
                        except (TypeError, ValueError):
                            return None

                    records.append({
                        'name': name,
                        'method': (row.get('discoverymethod') or 'Não informado').strip(),
                        'year': year,
                        'radius': number('pl_rade'),
                        'mass': number('pl_bmasse')
                    })
                methods_count = Counter(x['method'] for x in records if x['method'] != 'Não informado')
                years_count = Counter(x['year'] for x in records if x['year'] is not None)
                radii = [x['radius'] for x in records if x['radius'] is not None]
                masses = [x['mass'] for x in records if x['mass'] is not None]
                result = {
                    'total': len(records),
                    'methods': methods_count,
                    'years': years_count,
                    'radii': radii,
                    'masses': masses
                }
                win.after(0, lambda data=result: self._mostrar_eda(win, area, status, data))
            except Exception as exc:
                msg = str(exc)
                win.after(0, lambda m=msg: self._erro_eda(area, status, m))

        threading.Thread(target=worker, daemon=True).start()

    def _erro_eda(self, area, status, mensagem):
        for child in area.winfo_children():
            child.destroy()
        status.set('Não foi possível atualizar os dados.')
        tk.Label(area, text='Falha ao consultar os dados', bg=BG, fg=WARNING,
                 font=('Arial', 14, 'bold')).pack(pady=25)
        tk.Label(area, text=mensagem, bg=BG, fg=TEXT, wraplength=760,
                 justify='center').pack(pady=8)
        tk.Label(area, text='Verifique a conexão e tente novamente. O sistema especialista continua funcionando offline.',
                 bg=BG, fg=MUTED, wraplength=760).pack(pady=8)

    def _mostrar_eda(self, win, area, status, data):
        if not win.winfo_exists():
            return
        for child in area.winfo_children():
            child.destroy()
        status.set(f"Consulta concluída: {data['total']:,} registros recebidos.")
        cards = tk.Frame(area, bg=BG)
        cards.pack(fill='x', pady=(0, 12))
        for label, value in [
            ('Exoplanetas analisados', f"{data['total']:,}"),
            ('Métodos identificados', str(len(data['methods']))),
            ('Anos com descobertas', str(len(data['years'])))
        ]:
            card = tk.LabelFrame(cards, text=label, bg=PANEL, fg=ACCENT,
                                 padx=12, pady=8, font=('Arial', 9, 'bold'))
            card.pack(side='left', fill='both', expand=True, padx=5)
            tk.Label(card, text=value, bg=PANEL, fg=TEXT,
                     font=('Arial', 18, 'bold')).pack()
        stats = tk.LabelFrame(area, text='Estatística descritiva', bg=PANEL,
                              fg=ACCENT, padx=12, pady=8, font=('Arial', 10, 'bold'))
        stats.pack(fill='x', pady=5)
        for label, values in [
            ('Raio (R terrestre)', data['radii']),
            ('Massa (M terrestre)', data['masses'])
        ]:
            if values:
                text = (f'{label}: n={len(values):,} | média={statistics.mean(values):.2f} | '
                        f'mediana={statistics.median(values):.2f} | mínimo={min(values):.2f} | máximo={max(values):.2f}')
            else:
                text = f'{label}: sem dados numéricos válidos'
            tk.Label(stats, text=text, bg=PANEL, fg=TEXT,
                     font=('Arial', 9), anchor='w').pack(fill='x', pady=4)
        charts = tk.Frame(area, bg=BG)
        charts.pack(fill='both', expand=True, pady=8)
        self._grafico_eda(charts, 'Principais métodos de descoberta',
                          data['methods'].most_common(7))
        self._grafico_eda(charts, 'Descobertas por ano (10 anos mais recentes)',
                          sorted(data['years'].items())[-10:])
        tk.Label(area, text=('Interpretação: os gráficos descrevem os registros existentes na base consultada; '
                 'não representam a frequência real de planetas na galáxia. Valores ausentes foram ignorados '
                 'nos cálculos numéricos.'), bg=BG, fg=MUTED, font=('Arial', 8),
                 wraplength=820, justify='left').pack(fill='x', pady=(4, 0))

    @staticmethod
    def _grafico_eda(parent, title, items):
        frame = tk.LabelFrame(parent, text=title, bg=PANEL, fg=ACCENT,
                              font=('Arial', 9, 'bold'), padx=5, pady=5)
        frame.pack(side='left', fill='both', expand=True, padx=5)
        canvas = tk.Canvas(frame, width=400, height=220, bg='#ffffff', highlightthickness=0)
        canvas.pack(fill='both', expand=True)
        if not items:
            canvas.create_text(200, 110, text='Dados insuficientes')
            return
        max_value = max(v for _, v in items) or 1
        left, top, bottom = 38, 12, 55
        plot_h = 220 - top - bottom
        plot_w = 400 - left - 12
        gap = plot_w / len(items)
        bar_w = min(32, gap * .62)
        canvas.create_line(left, top, left, top + plot_h, fill='#555')
        canvas.create_line(left, top + plot_h, 390, top + plot_h, fill='#555')
        for i, (label, value) in enumerate(items):
            x = left + gap * (i + .5)
            bh = value / max_value * (plot_h - 12)
            y = top + plot_h - bh
            canvas.create_rectangle(x - bar_w / 2, y, x + bar_w / 2, top + plot_h,
                                    fill='#4b83b8', outline='')
            canvas.create_text(x, max(7, y - 8), text=str(value), font=('Arial', 7))
            name = str(label)
            if len(name) > 12:
                name = name[:11] + '…'
            canvas.create_text(x, top + plot_h + 7, text=name, anchor='n', font=('Arial', 7))

    def nova_analise(self):
        self.resultado = None
        self.mostrar_formulario()
        if hasattr(self, 'campo_nome'):
            self.campo_nome.delete(0, tk.END)


if __name__ == '__main__':
    root = tk.Tk()
    app = AstroExpertApp(root)
    root.mainloop()
