import csv
import hashlib
import io
import os
import secrets
import sqlite3
import statistics
import threading
import tkinter as tk
from collections import Counter
from tkinter import messagebox, ttk
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from PIL import Image, ImageTk
    PIL_DISPONIVEL = True
except ImportError:
    Image = ImageTk = None
    PIL_DISPONIVEL = False


# ============================================================
# PALETA DE CORES & IDENTIDADE VISUAL (DEEP SPACE UI)
# ============================================================
BG = '#050b16'           # Fundo espacial profundo
PANEL = '#0b1628'        # Cartões principais
PANEL2 = '#12233d'       # Elementos internos / hover
INPUT_BG = '#08101e'     # Fundo de inputs
BORDER = '#1e3a5f'       # Borda sutil
BORDER_GLOW = '#38bdf8'  # Borda ativa / destaque

TEXT = '#f8fafc'         # Branco estelar
MUTED = '#94a3b8'        # Cinza azulado suave
ACCENT = '#38bdf8'       # Ciano elétrico
ACCENT_ALT = '#818cf8'   # Índigo cósmico
BUTTON = '#0284c7'       # Botão primário
BUTTON_HOVER = '#0ea5e9'
BTN_SEC = '#162a46'      # Botão secundário
BTN_SEC_HOVER = '#1e3a5f'

SUCCESS = '#34d399'      # Verde esmeralda
WARNING = '#fbbf24'      # Âmbar dourado
DANGER = '#f87171'       # Coral alerta

FONT_FAMILY = 'Segoe UI'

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
    'R08': 'As características informadas não correspondem aos critérios definidos: tipo físico indeterminado.',
}


class BancoUsuarios:
    """Gerencia o banco SQLite de contas, perfis e histórico de análises."""

    def __init__(self, caminho_db):
        self.caminho_db = caminho_db
        self._inicializar_banco()

    def _conectar(self):
        conn = sqlite3.connect(self.caminho_db)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        return conn

    def _inicializar_banco(self):
        conn = self._conectar()
        try:
            with conn:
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
        finally:
            conn.close()

    @staticmethod
    def _gerar_hash(senha, salt):
        digest = hashlib.pbkdf2_hmac(
            'sha256', senha.encode('utf-8'), salt.encode('utf-8'), 120_000
        )
        return digest.hex()

    @staticmethod
    def _email_valido(email):
        if not email or '@' not in email:
            return False
        _, dominio = email.rsplit('@', 1)
        return '.' in dominio and not dominio.startswith('.') and not dominio.endswith('.')

    def cadastrar_usuario(self, email, nome_usuario, senha, tipo_perfil, instituicao='', bio=''):
        email_limpo = email.strip().lower()
        usuario_limpo = nome_usuario.strip()

        if not self._email_valido(email_limpo):
            return False, 'Informe um endereço de e-mail válido.'
        if len(usuario_limpo) < 2:
            return False, 'O nome de usuário deve ter pelo menos 2 caracteres.'
        if len(senha) < 6:
            return False, 'A senha deve ter pelo menos 6 caracteres.'
        if tipo_perfil not in TIPOS_PERFIL:
            return False, 'Selecione um tipo de perfil válido.'

        salt = secrets.token_hex(16)
        senha_hash = self._gerar_hash(senha, salt)

        conn = self._conectar()
        try:
            with conn:
                cur = conn.execute(
                    '''
                    INSERT INTO usuarios (email, nome_usuario, senha_hash, salt, tipo_perfil, instituicao, bio)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''',
                    (
                        email_limpo,
                        usuario_limpo,
                        senha_hash,
                        salt,
                        tipo_perfil,
                        instituicao.strip(),
                        bio.strip(),
                    ),
                )
            usuario = self.buscar_por_id(cur.lastrowid)
            return True, usuario
        except sqlite3.IntegrityError:
            return False, 'Já existe uma conta cadastrada com este e-mail.'
        finally:
            conn.close()

    def autenticar_usuario(self, email, senha):
        email_limpo = email.strip().lower()
        conn = self._conectar()
        try:
            row = conn.execute(
                'SELECT * FROM usuarios WHERE email = ?', (email_limpo,)
            ).fetchone()
        finally:
            conn.close()

        if not row:
            return False, 'E-mail ou senha inválidos.'

        hash_informado = self._gerar_hash(senha, row['salt'])
        if not secrets.compare_digest(hash_informado, row['senha_hash']):
            return False, 'E-mail ou senha inválidos.'

        return True, dict(row)

    def buscar_por_id(self, user_id):
        conn = self._conectar()
        try:
            row = conn.execute(
                'SELECT * FROM usuarios WHERE id = ?', (user_id,)
            ).fetchone()
        finally:
            conn.close()
        return dict(row) if row else None

    def atualizar_perfil(self, user_id, nome_usuario, tipo_perfil, instituicao, bio, nova_senha=''):
        usuario_limpo = nome_usuario.strip()
        if len(usuario_limpo) < 2:
            return False, 'O nome de usuário deve ter pelo menos 2 caracteres.'
        if tipo_perfil not in TIPOS_PERFIL:
            return False, 'Selecione um tipo de perfil válido.'
        if nova_senha and len(nova_senha) < 6:
            return False, 'A nova senha deve ter pelo menos 6 caracteres.'

        conn = self._conectar()
        try:
            with conn:
                if nova_senha:
                    salt = secrets.token_hex(16)
                    senha_hash = self._gerar_hash(nova_senha, salt)
                    conn.execute(
                        '''
                        UPDATE usuarios
                        SET nome_usuario = ?, tipo_perfil = ?, instituicao = ?, bio = ?, senha_hash = ?, salt = ?
                        WHERE id = ?
                        ''',
                        (
                            usuario_limpo,
                            tipo_perfil,
                            instituicao.strip(),
                            bio.strip(),
                            senha_hash,
                            salt,
                            user_id,
                        ),
                    )
                else:
                    conn.execute(
                        '''
                        UPDATE usuarios
                        SET nome_usuario = ?, tipo_perfil = ?, instituicao = ?, bio = ?
                        WHERE id = ?
                        ''',
                        (
                            usuario_limpo,
                            tipo_perfil,
                            instituicao.strip(),
                            bio.strip(),
                            user_id,
                        ),
                    )
        finally:
            conn.close()

        atualizado = self.buscar_por_id(user_id)
        return True, atualizado

    def registrar_analise(self, user_id, nome_planeta, classificacao, composicao, regras):
        conn = self._conectar()
        try:
            with conn:
                conn.execute(
                    '''
                    INSERT INTO historico_analises (usuario_id, nome_planeta, classificacao, composicao, regras)
                    VALUES (?, ?, ?, ?, ?)
                    ''',
                    (user_id, nome_planeta.strip(), classificacao, composicao, ', '.join(regras)),
                )
        finally:
            conn.close()

    def listar_analises(self, user_id, limite=10):
        conn = self._conectar()
        try:
            rows = conn.execute(
                '''
                SELECT nome_planeta, classificacao, composicao, regras, analisado_em
                FROM historico_analises
                WHERE usuario_id = ?
                ORDER BY id DESC
                LIMIT ?
                ''',
                (user_id, limite),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]


def classificar_planeta(dados):
    regras = []
    if dados['localizacao'] == 'Sistema Solar':
        localizacao = 'Sistema Solar'
        regras.append('R01')
    else:
        localizacao = 'Exoplaneta'
        regras.append('R02')

    superficie = dados['superficie']
    composicao = dados['composicao']
    atmosfera = dados['atmosfera']
    massa = dados['massa']

    if superficie == 'Sim' and composicao == 'Rochas e metais':
        if massa == 'Grande':
            tipo, regra = 'Super-Terra', 'R07'
        else:
            tipo, regra = 'Planeta Rochoso', 'R03'
    elif (
        superficie == 'Não'
        and composicao == 'Hidrogênio e hélio'
        and atmosfera == 'Densa'
        and massa == 'Grande'
    ):
        tipo, regra = 'Gigante Gasoso', 'R04'
    elif (
        superficie == 'Não'
        and composicao == 'Materiais voláteis/gelo'
        and atmosfera in ('Densa', 'Significativa')
        and massa == 'Grande'
    ):
        tipo, regra = 'Gigante de Gelo', 'R05'
    elif (
        superficie == 'Não'
        and composicao == 'Materiais voláteis/gelo'
        and atmosfera in ('Densa', 'Significativa')
        and massa in ('Pequena', 'Média')
    ):
        tipo, regra = 'Mini-Netuno', 'R06'
    else:
        tipo, regra = 'Tipo físico indeterminado', 'R08'

    regras.append(regra)
    return {
        'localizacao': localizacao,
        'tipo': tipo,
        'classificacao': f'{localizacao} - {tipo}',
        'regras': regras,
        'dados': dict(dados),
    }


CATALOGO_PLANETAS = [
    {
        'nome': 'Mercúrio',
        'tipo': 'Planeta Rochoso',
        'descricao': 'Mundo rochoso, pequeno e muito próximo do Sol.',
        'imagem': 'mercurio',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Sim',
            'composicao': 'Rochas e metais',
            'atmosfera': 'Ausente',
            'massa': 'Pequena',
        },
    },
    {
        'nome': 'Vênus',
        'tipo': 'Planeta Rochoso',
        'descricao': 'Planeta rochoso com atmosfera extremamente densa.',
        'imagem': 'venus',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Sim',
            'composicao': 'Rochas e metais',
            'atmosfera': 'Densa',
            'massa': 'Pequena',
        },
    },
    {
        'nome': 'Terra',
        'tipo': 'Planeta Rochoso',
        'descricao': 'Planeta rochoso com água líquida na superfície.',
        'imagem': 'terra',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Sim',
            'composicao': 'Rochas e metais',
            'atmosfera': 'Densa',
            'massa': 'Média',
        },
    },
    {
        'nome': 'Marte',
        'tipo': 'Planeta Rochoso',
        'descricao': 'Mundo rochoso conhecido por sua coloração avermelhada.',
        'imagem': 'marte',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Sim',
            'composicao': 'Rochas e metais',
            'atmosfera': 'Fina',
            'massa': 'Pequena',
        },
    },
    {
        'nome': 'Júpiter',
        'tipo': 'Gigante Gasoso',
        'descricao': 'O maior planeta do Sistema Solar, rico em hidrogênio e hélio.',
        'imagem': 'jupiter',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Não',
            'composicao': 'Hidrogênio e hélio',
            'atmosfera': 'Densa',
            'massa': 'Grande',
        },
    },
    {
        'nome': 'Saturno',
        'tipo': 'Gigante Gasoso',
        'descricao': 'Gigante gasoso conhecido por seu amplo sistema de anéis.',
        'imagem': 'saturno',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Não',
            'composicao': 'Hidrogênio e hélio',
            'atmosfera': 'Densa',
            'massa': 'Grande',
        },
    },
    {
        'nome': 'Urano',
        'tipo': 'Gigante de Gelo',
        'descricao': 'Gigante de gelo com atmosfera rica em compostos voláteis.',
        'imagem': 'urano',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Não',
            'composicao': 'Materiais voláteis/gelo',
            'atmosfera': 'Densa',
            'massa': 'Grande',
        },
    },
    {
        'nome': 'Netuno',
        'tipo': 'Gigante de Gelo',
        'descricao': 'Gigante de gelo distante, com atmosfera dinâmica.',
        'imagem': 'netuno',
        'dados': {
            'localizacao': 'Sistema Solar',
            'superficie': 'Não',
            'composicao': 'Materiais voláteis/gelo',
            'atmosfera': 'Densa',
            'massa': 'Grande',
        },
    },
]

CATALOGO_EXOPLANETAS = [
    {
        'nome': '55 Cancri e',
        'tipo': 'Super-Terra (indicativo)',
        'composicao_detalhada': 'Rochas, silicatos/metais e envelopes voláteis/atmosféricos em estudo.',
        'descricao': 'Super-Terra ultrarrápida (órbita ~0,7 dia) em torno de estrela tipo K.',
        'ilustracao': 'super',
        'dados': {
            'localizacao': 'Fora do Sistema Solar',
            'superficie': 'Sim',
            'composicao': 'Rochas e metais',
            'atmosfera': 'Significativa',
            'massa': 'Grande',
        },
    },
    {
        'nome': 'TRAPPIST-1 e',
        'tipo': 'Planeta Rochoso',
        'composicao_detalhada': 'Mundo terrestre rochoso de densidade compatível com núcleo metálico/rochoso.',
        'descricao': 'Exoplaneta rochoso na zona habitável da estrela anã ultrafria TRAPPIST-1.',
        'ilustracao': 'terra',
        'dados': {
            'localizacao': 'Fora do Sistema Solar',
            'superficie': 'Sim',
            'composicao': 'Rochas e metais',
            'atmosfera': 'Fina',
            'massa': 'Pequena',
        },
    },
    {
        'nome': 'Kepler-186 f',
        'tipo': 'Super-Terra (indicativo)',
        'composicao_detalhada': 'Provável composição rochosa/gelada em estudo na zona habitável.',
        'descricao': 'Primeiro planeta de tamanho próximo ao da Terra na zona habitável de outra estrela.',
        'ilustracao': 'terra',
        'dados': {
            'localizacao': 'Fora do Sistema Solar',
            'superficie': 'Sim',
            'composicao': 'Rochas e metais',
            'atmosfera': 'Significativa',
            'massa': 'Grande',
        },
    },
    {
        'nome': 'K2-18 b',
        'tipo': 'Mini-Netuno (indicativo)',
        'composicao_detalhada': 'Atmosfera rica em hidrogênio com detecções de metano (CH4) e CO2 pelo JWST; modelo em debate.',
        'descricao': 'Sub-Netuno na zona habitável a ~120 anos-luz, alvo frequente de estudos atmosféricos.',
        'ilustracao': 'mini',
        'dados': {
            'localizacao': 'Fora do Sistema Solar',
            'superficie': 'Não',
            'composicao': 'Materiais voláteis/gelo',
            'atmosfera': 'Densa',
            'massa': 'Média',
        },
    },
    {
        'nome': 'HD 189733 b',
        'tipo': 'Gigante Gasoso',
        'composicao_detalhada': 'Predominância de hidrogênio e hélio, com nuvens de silicatos em atmosfera quente.',
        'descricao': 'Júpiter quente próximo à sua estrela, com coloração azulada associada a dispersão/nuvens.',
        'ilustracao': 'gasoso',
        'dados': {
            'localizacao': 'Fora do Sistema Solar',
            'superficie': 'Não',
            'composicao': 'Hidrogênio e hélio',
            'atmosfera': 'Densa',
            'massa': 'Grande',
        },
    },
    {
        'nome': 'WASP-121 b',
        'tipo': 'Gigante Gasoso',
        'composicao_detalhada': 'Envelope rico em hidrogênio e hélio com metais vaporizados em alta atmosfera.',
        'descricao': 'Júpiter ultraquente de órbita curta (~1,3 dia) ao redor de estrela tipo F.',
        'ilustracao': 'gasoso',
        'dados': {
            'localizacao': 'Fora do Sistema Solar',
            'superficie': 'Não',
            'composicao': 'Hidrogênio e hélio',
            'atmosfera': 'Densa',
            'massa': 'Grande',
        },
    },
]


class AstroExpertApp:
    def __init__(self, root):
        self.root = root
        root.title('AstroExpert | Classificação Planetária & Ciência de Dados')
        root.geometry('1100x790')
        root.minsize(960, 710)
        root.configure(bg=BG)

        self.campos = {}
        self.campo_nome = None
        self.resultado = None
        self.imagens_cache = {}
        self.usuario_atual = None

        self.diretorio_base = os.path.dirname(os.path.abspath(__file__))
        self.banco_usuarios = BancoUsuarios(
            os.path.join(self.diretorio_base, 'astroexpert_usuarios.db')
        )

        candidatos_imagens = [
            os.path.join(self.diretorio_base, 'imagens'),
            os.path.join(self.diretorio_base, 'astroexpert_imagens'),
            os.path.join(os.getcwd(), 'imagens'),
            os.path.join(os.getcwd(), 'astroexpert_imagens'),
        ]
        self.diretorio_imagens = next(
            (
                pasta
                for pasta in candidatos_imagens
                if os.path.isdir(pasta)
                and self._encontrar_arquivo_imagem(pasta, 'jupiter') is not None
            ),
            candidatos_imagens[0],
        )

        self.container = tk.Frame(root, bg=BG)
        self.container.pack(fill='both', expand=True)

        self._configurar_estilos()
        self.mostrar_introducao()

    def _configurar_estilos(self):
        style = ttk.Style()
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass

        style.configure(
            'Astro.TCombobox',
            fieldbackground=INPUT_BG,
            background=PANEL2,
            foreground=TEXT,
            arrowcolor=ACCENT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=8,
            font=(FONT_FAMILY, 10),
        )
        style.map(
            'Astro.TCombobox',
            fieldbackground=[('readonly', INPUT_BG)],
            selectbackground=[('readonly', INPUT_BG)],
            selectforeground=[('readonly', TEXT)],
            bordercolor=[('focus', BORDER_GLOW), ('hover', ACCENT)],
        )

        # Estiliza a lista suspensa do Combobox
        self.root.option_add('*TCombobox*Listbox.background', PANEL2)
        self.root.option_add('*TCombobox*Listbox.foreground', TEXT)
        self.root.option_add('*TCombobox*Listbox.selectBackground', BUTTON)
        self.root.option_add('*TCombobox*Listbox.selectForeground', TEXT)
        self.root.option_add('*TCombobox*Listbox.font', (FONT_FAMILY, 10))

    @staticmethod
    def _encontrar_arquivo_imagem(pasta, nome_base):
        mapa_acentos = str.maketrans(
            'áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇ',
            'aaaaeeiooouucAAAAEEIOOOUUC',
        )
        limpo = nome_base.lower().translate(mapa_acentos)
        for ext in ('.png', '.jpg', '.jpeg', '.webp'):
            candidato = os.path.join(pasta, limpo + ext)
            if os.path.isfile(candidato):
                return candidato
        return None

    def limpar_tela(self):
        for widget in self.container.winfo_children():
            widget.destroy()

    # ------------------------------------------------------------
    # COMPONENTES DE UI REUTILIZÁVEIS
    # ------------------------------------------------------------
    def criar_card(self, pai, padx=20, pady=18, destaque=False):
        return tk.Frame(
            pai,
            bg=PANEL,
            padx=padx,
            pady=pady,
            highlightthickness=1,
            highlightbackground=BORDER_GLOW if destaque else BORDER,
        )

    def criar_input(self, pai, senha=False, font_size=10, ipady=6):
        ent = tk.Entry(
            pai,
            font=(FONT_FAMILY, font_size),
            bg=INPUT_BG,
            fg=TEXT,
            insertbackground=ACCENT,
            relief='flat',
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER_GLOW,
            show='•' if senha else '',
        )
        return ent

    def botao(self, pai, texto, comando, destaque=True, largura=18, pady=9, font_size=10):
        bg_normal = BUTTON if destaque else BTN_SEC
        bg_hover = BUTTON_HOVER if destaque else BTN_SEC_HOVER
        borda = ACCENT if destaque else BORDER

        btn = tk.Button(
            pai,
            text=texto,
            command=comando,
            width=largura,
            bg=bg_normal,
            fg=TEXT,
            activebackground=bg_hover,
            activeforeground=TEXT,
            relief='flat',
            bd=0,
            highlightthickness=1,
            highlightbackground=borda,
            font=(FONT_FAMILY, font_size, 'bold'),
            padx=14,
            pady=pady,
            cursor='hand2',
        )
        btn.bind('<Enter>', lambda _: btn.configure(bg=bg_hover))
        btn.bind('<Leave>', lambda _: btn.configure(bg=bg_normal))
        return btn

    def cabecalho(self, subtitulo):
        wrapper = tk.Frame(self.container, bg=BG)
        wrapper.pack(fill='x', padx=36, pady=(20, 12))

        topo = tk.Frame(wrapper, bg=BG)
        topo.pack(fill='x')

        # Identidade à esquerda
        esq = tk.Frame(topo, bg=BG)
        esq.pack(side='left', fill='x', expand=True)

        marca_row = tk.Frame(esq, bg=BG)
        marca_row.pack(anchor='w')

        tk.Label(
            marca_row,
            text='✦ ASTROEXPERT',
            bg=BG,
            fg=TEXT,
            font=(FONT_FAMILY, 21, 'bold'),
        ).pack(side='left')

        tk.Label(
            marca_row,
            text='  SISTEMA ESPECIALISTA  ',
            bg=PANEL2,
            fg=ACCENT,
            font=(FONT_FAMILY, 8, 'bold'),
            pady=3,
        ).pack(side='left', padx=(12, 0))

        tk.Label(
            esq,
            text=subtitulo,
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 10),
        ).pack(anchor='w', pady=(4, 0))

        # Status da conta à direita
        dir_box = tk.Frame(
            topo,
            bg=PANEL,
            padx=14,
            pady=8,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        dir_box.pack(side='right')

        if self.usuario_atual:
            tk.Label(
                dir_box,
                text='●',
                bg=PANEL,
                fg=SUCCESS,
                font=(FONT_FAMILY, 9),
            ).pack(side='left', padx=(0, 6))

            info = f"@{self.usuario_atual['nome_usuario']}  •  {self.usuario_atual['tipo_perfil']}"
            tk.Label(
                dir_box,
                text=info,
                bg=PANEL,
                fg=TEXT,
                font=(FONT_FAMILY, 9, 'bold'),
            ).pack(side='left', padx=(0, 12))

            self.botao(
                dir_box, 'MEU PERFIL', self.mostrar_perfil, True, largura=11, pady=4, font_size=8
            ).pack(side='left', padx=(0, 6))
            self.botao(
                dir_box, 'SAIR', self.sair_conta, False, largura=6, pady=4, font_size=8
            ).pack(side='left')
        else:
            tk.Label(
                dir_box,
                text='○ Modo Visitante',
                bg=PANEL,
                fg=MUTED,
                font=(FONT_FAMILY, 9),
            ).pack(side='left', padx=(0, 12))
            self.botao(
                dir_box,
                'ENTRAR / CRIAR CONTA',
                lambda: self.mostrar_conta('login'),
                True,
                largura=20,
                pady=5,
                font_size=8,
            ).pack(side='left')

        # Linha divisória luminosa sutil
        tk.Frame(wrapper, bg=BORDER, height=1).pack(fill='x', pady=(14, 0))

    def sair_conta(self):
        self.usuario_atual = None
        messagebox.showinfo('Sessão encerrada', 'Você saiu da sua conta.')
        self.mostrar_introducao()

    # ------------------------------------------------------------
    # MÓDULO DE CONTA, CADASTRO, PERFIL E HISTÓRICO
    # ------------------------------------------------------------
    def mostrar_conta(self, modo='login'):
        self.limpar_tela()
        sub = (
            'Acesse sua conta para sincronizar análises no banco de dados'
            if modo == 'login'
            else 'Cadastre seu perfil acadêmico, corporativo ou entusiasta'
        )
        self.cabecalho(sub)

        wrapper = tk.Frame(self.container, bg=BG)
        wrapper.pack(fill='both', expand=True, padx=140, pady=10)

        abas = tk.Frame(wrapper, bg=BG)
        abas.pack(fill='x', pady=(0, 12))
        self.botao(
            abas,
            'ENTRAR NA CONTA',
            lambda: self.mostrar_conta('login'),
            destaque=(modo == 'login'),
            largura=20,
        ).pack(side='left', padx=(0, 8))
        self.botao(
            abas,
            'CRIAR NOVA CONTA',
            lambda: self.mostrar_conta('cadastro'),
            destaque=(modo == 'cadastro'),
            largura=20,
        ).pack(side='left')

        card = self.criar_card(wrapper, padx=32, pady=24)
        card.pack(fill='both', expand=True)

        if modo == 'login':
            tk.Label(
                card,
                text='Bem-vindo de volta',
                bg=PANEL,
                fg=TEXT,
                font=(FONT_FAMILY, 18, 'bold'),
            ).pack(anchor='w')
            tk.Label(
                card,
                text='Informe suas credenciais para acessar seu histórico planetário.',
                bg=PANEL,
                fg=MUTED,
                font=(FONT_FAMILY, 10),
            ).pack(anchor='w', pady=(2, 18))

            tk.Label(
                card, text='E-mail', bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 10, 'bold')
            ).pack(anchor='w', pady=(4, 4))
            entry_email = self.criar_input(card, font_size=11, ipady=7)
            entry_email.pack(fill='x', ipady=7, pady=(0, 14))

            tk.Label(
                card, text='Senha', bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 10, 'bold')
            ).pack(anchor='w', pady=(4, 4))
            entry_senha = self.criar_input(card, senha=True, font_size=11, ipady=7)
            entry_senha.pack(fill='x', ipady=7, pady=(0, 22))

            def submeter_login():
                ok, res = self.banco_usuarios.autenticar_usuario(
                    entry_email.get(), entry_senha.get()
                )
                if not ok:
                    messagebox.showwarning('Falha ao entrar', res)
                    return
                self.usuario_atual = res
                messagebox.showinfo(
                    'Bem-vindo!',
                    f"Olá, {res['nome_usuario']}! Perfil: {res['tipo_perfil']}.",
                )
                self.mostrar_introducao()

            entry_senha.bind('<Return>', lambda _: submeter_login())
            self.botao(card, 'ENTRAR NO SISTEMA  →', submeter_login, True, 24).pack(anchor='w')
        else:
            tk.Label(
                card,
                text='Criar perfil no AstroExpert',
                bg=PANEL,
                fg=TEXT,
                font=(FONT_FAMILY, 17, 'bold'),
            ).pack(anchor='w', pady=(0, 10))

            def campo_texto(rotulo, senha=False, pady_baixo=8):
                tk.Label(
                    card, text=rotulo, bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 9, 'bold')
                ).pack(anchor='w', pady=(2, 3))
                ent = self.criar_input(card, senha=senha, font_size=10)
                ent.pack(fill='x', ipady=5, pady=(0, pady_baixo))
                return ent

            entry_usuario = campo_texto('Nome de usuário *')
            entry_email = campo_texto('E-mail *')

            tk.Label(
                card,
                text='Como você utilizará o AstroExpert? *',
                bg=PANEL,
                fg=TEXT,
                font=(FONT_FAMILY, 9, 'bold'),
            ).pack(anchor='w', pady=(2, 3))
            combo_tipo = ttk.Combobox(
                card, values=TIPOS_PERFIL, state='readonly', style='Astro.TCombobox'
            )
            combo_tipo.set(TIPOS_PERFIL[2])
            combo_tipo.pack(fill='x', pady=(0, 8))

            entry_instituicao = campo_texto('Empresa / Universidade / Observação (opcional)')
            entry_senha = campo_texto('Senha (mínimo 6 caracteres) *', senha=True)
            entry_confirma = campo_texto('Confirmar senha *', senha=True, pady_baixo=16)

            def submeter_cadastro():
                if entry_senha.get() != entry_confirma.get():
                    messagebox.showwarning(
                        'Senhas diferentes', 'A confirmação de senha não coincide.'
                    )
                    return
                ok, res = self.banco_usuarios.cadastrar_usuario(
                    email=entry_email.get(),
                    nome_usuario=entry_usuario.get(),
                    senha=entry_senha.get(),
                    tipo_perfil=combo_tipo.get(),
                    instituicao=entry_instituicao.get(),
                )
                if not ok:
                    messagebox.showwarning('Erro no cadastro', res)
                    return
                self.usuario_atual = res
                messagebox.showinfo(
                    'Conta criada', f"Conta criada com sucesso para {res['nome_usuario']}!"
                )
                self.mostrar_introducao()

            self.botao(card, 'CONCLUIR CADASTRO  →', submeter_cadastro, True, 24).pack(
                anchor='w'
            )

        rodape = tk.Frame(self.container, bg=BG)
        rodape.pack(fill='x', padx=140, pady=(4, 18))
        self.botao(
            rodape, '← VOLTAR AO INÍCIO', self.mostrar_introducao, False, 20
        ).pack(side='left')

    def mostrar_perfil(self):
        if not self.usuario_atual:
            self.mostrar_conta('login')
            return

        atual = (
            self.banco_usuarios.buscar_por_id(self.usuario_atual['id'])
            or self.usuario_atual
        )
        self.usuario_atual = atual
        analises = self.banco_usuarios.listar_analises(atual['id'], limite=8)

        self.limpar_tela()
        self.cabecalho('Painel do usuário | Gerencie seu perfil e consulte análises salvas')

        main = tk.Frame(self.container, bg=BG)
        main.pack(fill='both', expand=True, padx=44, pady=8)

        colunas = tk.Frame(main, bg=BG)
        colunas.pack(fill='both', expand=True)

        card = self.criar_card(colunas, padx=22, pady=18)
        card.pack(side='left', fill='both', expand=True, padx=(0, 12))

        tk.Label(
            card,
            text='Configurações do Perfil',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 16, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            card,
            text=f"Conta registrada: {atual['email']}",
            bg=PANEL,
            fg=ACCENT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w', pady=(2, 12))

        tk.Label(
            card, text='Nome de usuário', bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 9, 'bold')
        ).pack(anchor='w')
        entry_usuario = self.criar_input(card)
        entry_usuario.insert(0, atual['nome_usuario'])
        entry_usuario.pack(fill='x', ipady=5, pady=(3, 8))

        tk.Label(
            card,
            text='Tipo de conta / finalidade',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w')
        combo_tipo = ttk.Combobox(
            card, values=TIPOS_PERFIL, state='readonly', style='Astro.TCombobox'
        )
        combo_tipo.set(
            atual['tipo_perfil'] if atual['tipo_perfil'] in TIPOS_PERFIL else TIPOS_PERFIL[3]
        )
        combo_tipo.pack(fill='x', pady=(3, 8))

        tk.Label(
            card,
            text='Empresa, universidade ou grupo de estudo',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w')
        entry_inst = self.criar_input(card)
        entry_inst.insert(0, atual.get('instituicao') or '')
        entry_inst.pack(fill='x', ipady=5, pady=(3, 8))

        tk.Label(
            card,
            text='Bio / interesses em astronomia',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w')
        entry_bio = self.criar_input(card)
        entry_bio.insert(0, atual.get('bio') or '')
        entry_bio.pack(fill='x', ipady=5, pady=(3, 8))

        tk.Label(
            card,
            text='Nova senha (deixe em branco para manter)',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w')
        entry_nova_senha = self.criar_input(card, senha=True)
        entry_nova_senha.pack(fill='x', ipady=5, pady=(3, 14))

        def salvar_melhorias():
            ok, res = self.banco_usuarios.atualizar_perfil(
                user_id=atual['id'],
                nome_usuario=entry_usuario.get(),
                tipo_perfil=combo_tipo.get(),
                instituicao=entry_inst.get(),
                bio=entry_bio.get(),
                nova_senha=entry_nova_senha.get(),
            )
            if not ok:
                messagebox.showwarning('Atenção', res)
                return
            self.usuario_atual = res
            messagebox.showinfo(
                'Perfil atualizado', 'Suas informações de perfil foram salvas!'
            )
            self.mostrar_perfil()

        self.botao(card, 'SALVAR ALTERAÇÕES', salvar_melhorias, True, 22).pack(anchor='w')

        # Painel Direito: Histórico
        hist_box = self.criar_card(colunas, padx=20, pady=18)
        hist_box.pack(side='right', fill='both', expand=True, padx=(12, 0))

        tk.Label(
            hist_box,
            text='Histórico Recente de Análises',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 15, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            hist_box,
            text='Últimas classificações registradas na sua conta',
            bg=PANEL,
            fg=MUTED,
            font=(FONT_FAMILY, 9),
        ).pack(anchor='w', pady=(2, 12))

        if not analises:
            vazio = tk.Frame(hist_box, bg=PANEL2, padx=16, pady=20)
            vazio.pack(fill='x', pady=8)
            tk.Label(
                vazio,
                text='Nenhuma análise registrada ainda.\nExecute uma classificação planetária para preencher seu histórico.',
                bg=PANEL2,
                fg=MUTED,
                font=(FONT_FAMILY, 9),
                justify='left',
            ).pack(anchor='w')
        else:
            for item in analises:
                bloco = tk.Frame(
                    hist_box,
                    bg=PANEL2,
                    padx=12,
                    pady=8,
                    highlightthickness=1,
                    highlightbackground=BORDER,
                )
                bloco.pack(fill='x', pady=4)
                titulo = item['nome_planeta'] if item['nome_planeta'] else 'Mundo sem nome'
                topo_item = tk.Frame(bloco, bg=PANEL2)
                topo_item.pack(fill='x')
                tk.Label(
                    topo_item,
                    text=f"🪐 {titulo}",
                    bg=PANEL2,
                    fg=TEXT,
                    font=(FONT_FAMILY, 10, 'bold'),
                ).pack(side='left')
                tk.Label(
                    topo_item,
                    text=item['classificacao'],
                    bg=PANEL2,
                    fg=SUCCESS,
                    font=(FONT_FAMILY, 9, 'bold'),
                ).pack(side='right')
                tk.Label(
                    bloco,
                    text=f"Composição: {item['composicao']}  •  Regras: {item['regras']}",
                    bg=PANEL2,
                    fg=MUTED,
                    font=(FONT_FAMILY, 8),
                    anchor='w',
                ).pack(fill='x', pady=(3, 0))

        rodape = tk.Frame(main, bg=BG)
        rodape.pack(fill='x', pady=14)
        self.botao(
            rodape, '← VOLTAR AO INÍCIO', self.mostrar_introducao, False, 20
        ).pack(side='left')

    # ------------------------------------------------------------
    # IMAGENS E ILUSTRAÇÕES APRIMORADAS
    # ------------------------------------------------------------
    def carregar_imagem_planeta(self, nome, tamanho=(180, 112)):
        if not PIL_DISPONIVEL or not nome:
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

    def _desenhar_estrelas(self, canvas, w, h):
        estrelas = [
            (0.08, 0.14, 2, '#ffffff'),
            (0.20, 0.28, 1, '#93c5fd'),
            (0.35, 0.12, 2, '#e0f2fe'),
            (0.56, 0.18, 1, '#ffffff'),
            (0.76, 0.11, 2, '#bae6fd'),
            (0.91, 0.25, 1, '#ffffff'),
            (0.12, 0.72, 1, '#cbd5e1'),
            (0.88, 0.75, 2, '#93c5fd'),
            (0.68, 0.85, 1, '#ffffff'),
            (0.26, 0.84, 2, '#e0f2fe'),
        ]
        for rx, ry, r, cor in estrelas:
            x, y = w * rx, h * ry
            canvas.create_oval(x - r, y - r, x + r, y + r, fill=cor, outline='')

    def ilustracao(self, canvas, tipo='terra'):
        canvas.delete('all')
        w = int(canvas.winfo_width() or int(canvas['width']))
        h = int(canvas.winfo_height() or int(canvas['height']))
        canvas.configure(bg=PANEL)
        self._desenhar_estrelas(canvas, w, h)

        colors = {
            'terra': ('#1d4ed8', '#34d399', '#1e3a8a'),
            'rochoso': ('#9a3412', '#fb923c', '#431407'),
            'super': ('#6d28d9', '#c084fc', '#2e1065'),
            'gasoso': ('#b45309', '#fcd34d', '#451a03'),
            'gelo': ('#0284c7', '#7dd3fc', '#082f49'),
            'mini': ('#4338ca', '#93c5fd', '#1e1b4b'),
            'indeterminado': ('#475569', '#94a3b8', '#1e293b'),
        }
        base, detail, glow = colors.get(tipo, colors['terra'])
        cx, cy = w * 0.50, h * 0.48
        radius = min(w, h) * 0.28

        # Halo atmosférico externo
        canvas.create_oval(
            cx - radius * 1.18,
            cy - radius * 1.18,
            cx + radius * 1.18,
            cy + radius * 1.18,
            fill=glow,
            outline='',
        )

        # Anéis planetários (traseiro)
        if tipo in ('gasoso', 'gelo', 'mini'):
            canvas.create_oval(
                cx - radius * 1.75,
                cy - radius * 0.36,
                cx + radius * 1.75,
                cy + radius * 0.36,
                outline='#94a3b8',
                width=4,
            )

        # Corpo principal
        canvas.create_oval(
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius,
            fill=base,
            outline=detail,
            width=2,
        )

        # Detalhes atmosféricos / continentes
        canvas.create_arc(
            cx - radius * 0.84,
            cy - radius * 0.80,
            cx + radius * 0.84,
            cy + radius * 0.80,
            start=200,
            extent=130,
            style='arc',
            outline=detail,
            width=7,
        )
        canvas.create_oval(
            cx - radius * 0.45,
            cy - radius * 0.22,
            cx - radius * 0.05,
            cy + radius * 0.16,
            fill=detail,
            outline='',
        )
        canvas.create_text(
            w / 2,
            h - 12,
            text='SIMULAÇÃO VISUAL ESQUEMÁTICA',
            fill=MUTED,
            font=(FONT_FAMILY, 7, 'bold'),
        )

    def ilustracao_catalogo(self, canvas, planeta):
        canvas.delete('all')
        canvas.configure(bg=PANEL)
        w = int(canvas.winfo_width() or int(canvas['width']))
        h = int(canvas.winfo_height() or int(canvas['height']))
        self._desenhar_estrelas(canvas, w, h)

        cx, cy, radius = w / 2, h / 2 - 4, min(w, h) * 0.30
        styles = {
            'mercurio': ('#64748b', '#cbd5e1', '#1e293b'),
            'venus': ('#b45309', '#fde68a', '#451a03'),
            'terra': ('#1d4ed8', '#34d399', '#172554'),
            'marte': ('#b91c1c', '#fca5a5', '#450a0a'),
            'jupiter': ('#b45309', '#fed7aa', '#431407'),
            'saturno': ('#ca8a04', '#fef08a', '#422006'),
            'urano': ('#0891b2', '#a5f3fc', '#083344'),
            'netuno': ('#1d4ed8', '#93c5fd', '#172554'),
        }
        base, detail, glow = styles.get(planeta, styles['terra'])

        canvas.create_oval(
            cx - radius * 1.15,
            cy - radius * 1.15,
            cx + radius * 1.15,
            cy + radius * 1.15,
            fill=glow,
            outline='',
        )

        if planeta in ('saturno', 'urano', 'netuno'):
            canvas.create_oval(
                cx - radius * 1.80,
                cy - radius * 0.40,
                cx + radius * 1.80,
                cy + radius * 0.40,
                outline='#fde047' if planeta == 'saturno' else '#67e8f9',
                width=4,
            )

        canvas.create_oval(
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius,
            fill=base,
            outline=detail,
            width=1,
        )

        if planeta == 'jupiter':
            for offset, width in [(-12, 4), (-2, 6), (11, 4)]:
                canvas.create_arc(
                    cx - radius * 0.88,
                    cy - radius * 0.88 + offset,
                    cx + radius * 0.88,
                    cy + radius * 0.88 + offset,
                    start=190,
                    extent=160,
                    style='arc',
                    outline=detail,
                    width=width,
                )
            canvas.create_oval(
                cx + 8, cy + 4, cx + 20, cy + 12, fill='#dc2626', outline=''
            )
        elif planeta == 'terra':
            canvas.create_oval(
                cx - radius * 0.55,
                cy - radius * 0.35,
                cx - radius * 0.08,
                cy + radius * 0.08,
                fill=detail,
                outline='',
            )
            canvas.create_oval(
                cx + radius * 0.08,
                cy - radius * 0.12,
                cx + radius * 0.58,
                cy + radius * 0.40,
                fill=detail,
                outline='',
            )
        elif planeta in ('marte', 'mercurio'):
            cor_cratera = '#7f1d1d' if planeta == 'marte' else '#475569'
            for dx, dy, rr in [(-10, -6, 4), (9, 8, 5), (2, -14, 3)]:
                canvas.create_oval(
                    cx + dx - rr,
                    cy + dy - rr,
                    cx + dx + rr,
                    cy + dy + rr,
                    fill=cor_cratera,
                    outline='',
                )
        elif planeta == 'venus':
            for offset in [-10, 0, 10]:
                canvas.create_arc(
                    cx - radius * 0.8,
                    cy - radius * 0.75 + offset,
                    cx + radius * 0.8,
                    cy + radius * 0.75 + offset,
                    start=195,
                    extent=145,
                    style='arc',
                    outline=detail,
                    width=3,
                )
        elif planeta in ('saturno', 'urano', 'netuno'):
            canvas.create_arc(
                cx - radius * 0.82,
                cy - radius * 0.7,
                cx + radius * 0.82,
                cy + radius * 0.7,
                start=205,
                extent=125,
                style='arc',
                outline=detail,
                width=3,
            )

    # ------------------------------------------------------------
    # CATÁLOGOS (SISTEMA SOLAR E EXOPLANETAS POPULARES)
    # ------------------------------------------------------------
    def mostrar_catalogo(self):
        self.limpar_tela()
        self.cabecalho('Catálogo planetário | Mundos do Sistema Solar')

        intro = tk.Frame(self.container, bg=BG)
        intro.pack(fill='x', padx=36, pady=(0, 8))
        tk.Label(
            intro,
            text='Explore os oito planetas do Sistema Solar',
            bg=BG,
            fg=TEXT,
            font=(FONT_FAMILY, 17, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            intro,
            text='Clique em "TESTAR NO SISTEMA" para preencher automaticamente o formulário com os parâmetros reais do planeta.',
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 9),
        ).pack(anchor='w', pady=(2, 0))

        grade = tk.Frame(self.container, bg=BG)
        grade.pack(fill='both', expand=True, padx=30, pady=4)
        for coluna in range(4):
            grade.grid_columnconfigure(coluna, weight=1, uniform='planetas')

        for indice, planeta in enumerate(CATALOGO_PLANETAS):
            linha, coluna = divmod(indice, 4)
            card = self.criar_card(grade, padx=10, pady=10)
            card.grid(row=linha, column=coluna, sticky='nsew', padx=6, pady=6)

            # Efeito hover no cartão
            card.bind('<Enter>', lambda _, c=card: c.configure(highlightbackground=BORDER_GLOW))
            card.bind('<Leave>', lambda _, c=card: c.configure(highlightbackground=BORDER))

            foto = self.carregar_imagem_planeta(planeta['imagem'], (180, 104))
            if foto is not None:
                imagem = tk.Label(card, image=foto, bg=PANEL, bd=0)
                imagem.image = foto
                imagem.pack(fill='x', pady=(0, 4))
            else:
                imagem = tk.Canvas(
                    card, width=180, height=104, bg=PANEL, highlightthickness=0
                )
                imagem.pack(fill='x')
                self.ilustracao_catalogo(imagem, planeta['imagem'])

            tk.Label(
                card, text=planeta['nome'], bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 12, 'bold')
            ).pack(pady=(4, 2))

            tk.Label(
                card,
                text=f" {planeta['tipo'].upper()} ",
                bg=PANEL2,
                fg=ACCENT,
                font=(FONT_FAMILY, 7, 'bold'),
                pady=2,
            ).pack()

            tk.Label(
                card,
                text=planeta['descricao'],
                bg=PANEL,
                fg=MUTED,
                font=(FONT_FAMILY, 8),
                wraplength=195,
                height=3,
                justify='center',
            ).pack(pady=(6, 8))

            self.botao(
                card,
                'TESTAR NO SISTEMA',
                lambda p=planeta: self.usar_planeta_catalogo(p),
                True,
                largura=18,
                pady=6,
                font_size=8,
            ).pack(pady=(0, 2))

        footer = tk.Frame(self.container, bg=BG)
        footer.pack(fill='x', padx=36, pady=(4, 18))
        self.botao(
            footer, '← VOLTAR AO INÍCIO', self.mostrar_introducao, False, 20
        ).pack(side='left')
        self.botao(
            footer,
            'VER EXOPLANETAS  →',
            self.mostrar_catalogo_exoplanetas,
            False,
            21,
        ).pack(side='left', padx=10)

        imagens_encontradas = sum(
            1
            for nome in (
                'mercurio', 'venus', 'terra', 'marte',
                'jupiter', 'saturno', 'urano', 'netuno',
            )
            if self._encontrar_arquivo_imagem(self.diretorio_imagens, nome) is not None
        )
        if not PIL_DISPONIVEL:
            origem = 'Modo vetorial ativo (Pillow não instalado)'
        else:
            origem = f'Imagens locais: {imagens_encontradas}/8 carregadas'
        tk.Label(footer, text=origem, bg=BG, fg=MUTED, font=(FONT_FAMILY, 8)).pack(
            side='right', pady=10
        )

    def mostrar_catalogo_exoplanetas(self):
        self.limpar_tela()
        self.cabecalho('Catálogo de exoplanetas | Mundos além do Sistema Solar')

        intro = tk.Frame(self.container, bg=BG)
        intro.pack(fill='x', padx=36, pady=(0, 8))
        tk.Label(
            intro,
            text='Exoplanetas populares e suas composições',
            bg=BG,
            fg=TEXT,
            font=(FONT_FAMILY, 17, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            intro,
            text='Exemplos didáticos baseados em observações astronômicas. Selecione qualquer mundo para simular sua classificação.',
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 9),
        ).pack(anchor='w', pady=(2, 0))

        grade = tk.Frame(self.container, bg=BG)
        grade.pack(fill='both', expand=True, padx=30, pady=4)
        for col in range(3):
            grade.grid_columnconfigure(col, weight=1, uniform='exo')

        for idx, exo in enumerate(CATALOGO_EXOPLANETAS):
            linha, coluna = divmod(idx, 3)
            card = self.criar_card(grade, padx=14, pady=12)
            card.grid(row=linha, column=coluna, sticky='nsew', padx=7, pady=7)

            card.bind('<Enter>', lambda _, c=card: c.configure(highlightbackground=BORDER_GLOW))
            card.bind('<Leave>', lambda _, c=card: c.configure(highlightbackground=BORDER))

            canvas = tk.Canvas(
                card, width=180, height=92, bg=PANEL, highlightthickness=0
            )
            canvas.pack(fill='x')
            self.ilustracao(canvas, exo['ilustracao'])

            topo_exo = tk.Frame(card, bg=PANEL)
            topo_exo.pack(fill='x', pady=(6, 2))
            tk.Label(
                topo_exo, text=exo['nome'], bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 12, 'bold')
            ).pack(side='left')
            tk.Label(
                topo_exo,
                text=f" {exo['tipo']} ",
                bg=PANEL2,
                fg=ACCENT,
                font=(FONT_FAMILY, 7, 'bold'),
                pady=2,
            ).pack(side='right')

            tk.Label(
                card,
                text='Composição: ' + exo['composicao_detalhada'],
                bg=PANEL,
                fg=SUCCESS,
                font=(FONT_FAMILY, 8),
                wraplength=280,
                justify='left',
            ).pack(anchor='w', pady=(4, 3))
            tk.Label(
                card,
                text=exo['descricao'],
                bg=PANEL,
                fg=MUTED,
                font=(FONT_FAMILY, 8),
                wraplength=280,
                justify='left',
            ).pack(anchor='w', pady=(0, 10))

            self.botao(
                card,
                'TESTAR NO SISTEMA',
                lambda e=exo: self.usar_planeta_catalogo(e),
                True,
                largura=18,
                pady=6,
                font_size=8,
            ).pack(anchor='w')

        footer = tk.Frame(self.container, bg=BG)
        footer.pack(fill='x', padx=36, pady=(4, 18))
        self.botao(
            footer, '← VOLTAR AO INÍCIO', self.mostrar_introducao, False, 20
        ).pack(side='left')
        self.botao(
            footer, 'SISTEMA SOLAR', self.mostrar_catalogo, False, 18
        ).pack(side='left', padx=10)

    def usar_planeta_catalogo(self, planeta):
        self.mostrar_formulario()
        for chave, valor in planeta['dados'].items():
            if chave in self.campos:
                self.campos[chave].set(valor)
        if self.campo_nome is not None:
            self.campo_nome.delete(0, tk.END)
            self.campo_nome.insert(0, planeta['nome'])

    # ------------------------------------------------------------
    # INTRODUÇÃO, FORMULÁRIO E RESULTADO
    # ------------------------------------------------------------
    def mostrar_introducao(self):
        self.limpar_tela()
        self.cabecalho('Sistema especialista para classificação planetária e análise exploratória')

        body = tk.Frame(self.container, bg=BG)
        body.pack(fill='both', expand=True, padx=36, pady=12)

        # Painel Esquerdo (Hero)
        left = self.criar_card(body, padx=28, pady=26)
        left.pack(side='left', fill='both', expand=True, padx=(0, 14))

        tk.Label(
            left,
            text='MOTOR DE INFERÊNCIA ASTRONÔMICA',
            bg=PANEL,
            fg=ACCENT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w')

        tk.Label(
            left,
            text='Explore e classifique\nmundos planetários',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 26, 'bold'),
            justify='left',
        ).pack(anchor='w', pady=(6, 14))

        tk.Label(
            left,
            text=(
                'O AstroExpert combina regras de engenharia do conhecimento (R01–R08) '
                'com dados reais do NASA Exoplanet Archive para classificar planetas '
                'do Sistema Solar e exoplanetas.'
            ),
            bg=PANEL,
            fg=MUTED,
            font=(FONT_FAMILY, 11),
            wraplength=510,
            justify='left',
        ).pack(anchor='w', pady=(0, 22))

        tk.Label(
            left,
            text='RECURSOS DISPONÍVEIS',
            bg=PANEL,
            fg=ACCENT_ALT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w', pady=(0, 10))

        recursos = [
            ('👤', 'Contas e Perfis: Salve análises no banco SQLite e acompanhe seu histórico.'),
            ('🪐', 'Catálogo do Sistema Solar: Teste os 8 planetas com parâmetros reais.'),
            ('🔭', 'Exoplanetas Populares: Explore Super-Terras, Mini-Netunos e Júpiteres quentes.'),
            ('📊', 'Ciência de Dados (EDA): Estatísticas e gráficos ao vivo da base oficial da NASA.'),
        ]
        for icone, texto in recursos:
            linha = tk.Frame(left, bg=PANEL2, padx=12, pady=7)
            linha.pack(fill='x', pady=4)
            tk.Label(
                linha, text=icone, bg=PANEL2, fg=ACCENT, font=(FONT_FAMILY, 11)
            ).pack(side='left', padx=(0, 10))
            tk.Label(
                linha,
                text=texto,
                bg=PANEL2,
                fg=TEXT,
                font=(FONT_FAMILY, 9),
                wraplength=460,
                justify='left',
            ).pack(side='left', fill='x')

        # Painel Direito (Visualização)
        right = self.criar_card(body, padx=18, pady=18, destaque=True)
        right.pack(side='right', fill='y')

        art = tk.Canvas(right, width=340, height=310, bg=PANEL, highlightthickness=0)
        art.pack(padx=4, pady=6)
        self.ilustracao(art, 'terra')

        tk.Frame(right, bg=BORDER, height=1).pack(fill='x', pady=10)

        tk.Label(
            right,
            text='Da observação à classificação',
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 12, 'bold'),
        ).pack(pady=(2, 3))
        tk.Label(
            right,
            text='Base de conhecimento determinística\ncom 8 regras de inferência planetária.',
            bg=PANEL,
            fg=MUTED,
            font=(FONT_FAMILY, 9),
            justify='center',
        ).pack()

        # Barra de Ações Inferior
        footer = tk.Frame(self.container, bg=BG)
        footer.pack(fill='x', padx=36, pady=(4, 22))
        tk.Label(
            footer,
            text='Projeto Acadêmico  •  AstroExpert v1.7',
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 9),
        ).pack(side='left', pady=10)

        self.botao(
            footer, 'INICIAR ANÁLISE  →', self.mostrar_formulario, True, 21
        ).pack(side='right')
        self.botao(
            footer, 'SISTEMA SOLAR', self.mostrar_catalogo, False, 16
        ).pack(side='right', padx=(0, 8))
        self.botao(
            footer, 'EXOPLANETAS', self.mostrar_catalogo_exoplanetas, False, 16
        ).pack(side='right', padx=(0, 8))
        self.botao(
            footer, 'EXPLORAR DADOS (EDA)', self.abrir_analise_dados, False, 20
        ).pack(side='right', padx=(0, 8))

    def mostrar_formulario(self):
        self.limpar_tela()
        self.cabecalho('Etapa 1 de 2 | Parâmetros físicos e orbitais do planeta')

        main = tk.Frame(self.container, bg=BG)
        main.pack(fill='both', expand=True, padx=90, pady=8)

        topo_form = tk.Frame(main, bg=BG)
        topo_form.pack(fill='x', pady=(0, 12))
        tk.Label(
            topo_form,
            text='Dados para análise',
            bg=BG,
            fg=TEXT,
            font=(FONT_FAMILY, 19, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            topo_form,
            text='Selecione uma opção em cada atributo. O motor de inferência aplicará as regras correspondentes.',
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 10),
        ).pack(anchor='w', pady=(2, 0))

        panel = self.criar_card(main, padx=28, pady=22)
        panel.pack(fill='both', expand=True)

        name_row = tk.Frame(panel, bg=PANEL)
        name_row.pack(fill='x', pady=(0, 10))
        tk.Label(
            name_row,
            text='Nome do planeta ou designação (opcional)',
            bg=PANEL,
            fg=ACCENT,
            font=(FONT_FAMILY, 10, 'bold'),
            anchor='w',
        ).pack(fill='x', pady=(0, 5))
        self.campo_nome = self.criar_input(name_row, font_size=10)
        self.campo_nome.pack(fill='x', ipady=7)

        fields = [
            (
                '1. Onde o planeta está localizado?',
                'localizacao',
                ['Sistema Solar', 'Fora do Sistema Solar'],
            ),
            ('2. O planeta possui superfície sólida convencional?', 'superficie', ['Sim', 'Não']),
            (
                '3. Qual é sua composição predominante?',
                'composicao',
                ['Rochas e metais', 'Hidrogênio e hélio', 'Materiais voláteis/gelo'],
            ),
            (
                '4. Como é sua atmosfera?',
                'atmosfera',
                ['Densa', 'Significativa', 'Fina', 'Ausente'],
            ),
            ('5. Qual é sua massa aproximada?', 'massa', ['Pequena', 'Média', 'Grande']),
        ]
        self.campos = {}
        for question, key, options in fields:
            row = tk.Frame(panel, bg=PANEL)
            row.pack(fill='x', pady=7)
            tk.Label(
                row,
                text=question,
                bg=PANEL,
                fg=TEXT,
                font=(FONT_FAMILY, 10, 'bold'),
                anchor='w',
            ).pack(fill='x', pady=(0, 4))
            combo = ttk.Combobox(
                row, values=options, state='readonly', style='Astro.TCombobox'
            )
            combo.pack(fill='x')
            self.campos[key] = combo

        buttons = tk.Frame(main, bg=BG)
        buttons.pack(fill='x', pady=16)
        self.botao(buttons, '← VOLTAR', self.mostrar_introducao, False, 15).pack(
            side='left'
        )
        self.botao(buttons, 'LIMPAR CAMPOS', self.limpar_campos, False, 17).pack(
            side='left', padx=10
        )
        self.botao(buttons, 'ANALISAR PLANETA  →', self.analisar, True, 23).pack(
            side='right'
        )

    def limpar_campos(self):
        if self.campo_nome is not None:
            self.campo_nome.delete(0, tk.END)
        for field in self.campos.values():
            field.set('')

    def analisar(self):
        for field in self.campos.values():
            if not field.get():
                messagebox.showwarning(
                    'Dados incompletos',
                    'Preencha todos os campos antes de realizar a análise.',
                )
                field.focus_set()
                return

        self.resultado = classificar_planeta({k: v.get() for k, v in self.campos.items()})
        self.resultado['nome'] = (
            self.campo_nome.get().strip() if self.campo_nome is not None else ''
        )

        if self.usuario_atual:
            self.banco_usuarios.registrar_analise(
                user_id=self.usuario_atual['id'],
                nome_planeta=self.resultado['nome'],
                classificacao=self.resultado['classificacao'],
                composicao=self.resultado['dados']['composicao'],
                regras=self.resultado['regras'],
            )

        self.mostrar_resultado()

    def mostrar_resultado(self):
        if not self.resultado:
            self.mostrar_formulario()
            return
        r = self.resultado
        self.limpar_tela()
        self.cabecalho('Etapa 2 de 2 | Diagnóstico gerado pelo sistema especialista')

        content = tk.Frame(self.container, bg=BG)
        content.pack(fill='both', expand=True, padx=40, pady=8)

        # Card Principal do Resultado
        top = self.criar_card(content, padx=24, pady=18, destaque=True)
        top.pack(fill='x', pady=(0, 14))

        left = tk.Frame(top, bg=PANEL)
        left.pack(side='left', fill='both', expand=True)

        if r.get('nome'):
            tk.Label(
                left,
                text='CORPO CELESTE: ' + r['nome'].upper(),
                bg=PANEL,
                fg=MUTED,
                font=(FONT_FAMILY, 9, 'bold'),
            ).pack(anchor='w', pady=(0, 4))

        tk.Label(
            left,
            text='CLASSIFICAÇÃO FINAL',
            bg=PANEL,
            fg=ACCENT,
            font=(FONT_FAMILY, 9, 'bold'),
        ).pack(anchor='w')

        tk.Label(
            left,
            text=r['tipo'],
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 26, 'bold'),
            wraplength=540,
            justify='left',
        ).pack(anchor='w', pady=(4, 6))

        badges = tk.Frame(left, bg=PANEL)
        badges.pack(anchor='w', pady=(4, 0))
        tk.Label(
            badges,
            text=f" 📍 {r['localizacao']} ",
            bg=PANEL2,
            fg=TEXT,
            font=(FONT_FAMILY, 9, 'bold'),
            pady=4,
        ).pack(side='left', padx=(0, 8))
        tk.Label(
            badges,
            text=f" ✓ {r['classificacao']} ",
            bg=PANEL2,
            fg=SUCCESS,
            font=(FONT_FAMILY, 9, 'bold'),
            pady=4,
        ).pack(side='left')

        nome_imagem = next(
            (
                p['imagem']
                for p in CATALOGO_PLANETAS
                if p['nome'].casefold() == r.get('nome', '').casefold()
            ),
            None,
        )
        foto_resultado = (
            self.carregar_imagem_planeta(nome_imagem, (220, 170)) if nome_imagem else None
        )
        if foto_resultado is not None:
            art = tk.Label(top, image=foto_resultado, bg=PANEL, bd=0)
            art.image = foto_resultado
            art.pack(side='right', padx=5)
        else:
            art = tk.Canvas(top, width=220, height=170, bg=PANEL, highlightthickness=0)
            art.pack(side='right', padx=5)
            image_key = {
                'Planeta Rochoso': 'rochoso',
                'Super-Terra': 'super',
                'Gigante Gasoso': 'gasoso',
                'Gigante de Gelo': 'gelo',
                'Mini-Netuno': 'mini',
                'Tipo físico indeterminado': 'indeterminado',
            }.get(r['tipo'], 'terra')
            self.ilustracao(art, image_key)

        # Colunas Inferiores: Características vs Regras
        middle = tk.Frame(content, bg=BG)
        middle.pack(fill='both', expand=True)

        data_box = self.criar_card(middle, padx=18, pady=14)
        data_box.pack(side='left', fill='both', expand=True, padx=(0, 8))
        tk.Label(
            data_box,
            text='Características informadas',
            bg=PANEL,
            fg=ACCENT,
            font=(FONT_FAMILY, 11, 'bold'),
        ).pack(anchor='w', pady=(0, 8))

        labels = {
            'localizacao': 'Localização',
            'superficie': 'Superfície sólida',
            'composicao': 'Composição',
            'atmosfera': 'Atmosfera',
            'massa': 'Massa aproximada',
        }
        for key, label in labels.items():
            line = tk.Frame(data_box, bg=PANEL2, padx=10, pady=6)
            line.pack(fill='x', pady=3)
            tk.Label(
                line,
                text=label,
                bg=PANEL2,
                fg=MUTED,
                font=(FONT_FAMILY, 9),
                width=18,
                anchor='w',
            ).pack(side='left')
            tk.Label(
                line,
                text=r['dados'][key],
                bg=PANEL2,
                fg=TEXT,
                font=(FONT_FAMILY, 9, 'bold'),
                anchor='w',
            ).pack(side='left', fill='x', expand=True)

        rules_box = self.criar_card(middle, padx=18, pady=14)
        rules_box.pack(side='right', fill='both', expand=True, padx=(8, 0))
        tk.Label(
            rules_box,
            text='Trilha de inferência (Regras acionadas)',
            bg=PANEL,
            fg=ACCENT,
            font=(FONT_FAMILY, 11, 'bold'),
        ).pack(anchor='w', pady=(0, 8))

        for rule in r['regras']:
            r_card = tk.Frame(
                rules_box,
                bg=PANEL2,
                padx=12,
                pady=8,
                highlightthickness=1,
                highlightbackground=BORDER,
            )
            r_card.pack(fill='x', pady=4)
            tk.Label(
                r_card,
                text=f'REGRA {rule}',
                bg=PANEL2,
                fg=ACCENT_ALT,
                font=(FONT_FAMILY, 8, 'bold'),
            ).pack(anchor='w')
            tk.Label(
                r_card,
                text=REGRAS[rule],
                bg=PANEL2,
                fg=TEXT,
                font=(FONT_FAMILY, 9),
                wraplength=410,
                justify='left',
                anchor='w',
            ).pack(fill='x', pady=(2, 0))

        note = (
            '⚠ Nota metodológica: classificação indicativa baseada nas opções selecionadas. '
            'As categorias simplificam critérios planetários para fins didáticos e não substituem '
            'uma avaliação astronômica baseada em dados observacionais completos.'
        )
        tk.Label(
            content,
            text=note,
            bg=BG,
            fg=WARNING,
            font=(FONT_FAMILY, 8),
            wraplength=920,
            justify='left',
        ).pack(fill='x', pady=(12, 6))

        buttons = tk.Frame(content, bg=BG)
        buttons.pack(fill='x', pady=(6, 0))
        self.botao(
            buttons, '← EDITAR DADOS', self.mostrar_formulario, False, 17
        ).pack(side='left')
        self.botao(
            buttons, 'SISTEMA SOLAR', self.mostrar_catalogo, False, 15
        ).pack(side='left', padx=8)
        self.botao(
            buttons, 'EXOPLANETAS', self.mostrar_catalogo_exoplanetas, False, 15
        ).pack(side='left')
        self.botao(buttons, 'NOVA ANÁLISE', self.nova_analise, True, 17).pack(
            side='right'
        )

    # ------------------------------------------------------------
    # MÓDULO DE CIÊNCIA DE DADOS (EDA)
    # ------------------------------------------------------------
    def abrir_analise_dados(self):
        win = tk.Toplevel(self.root)
        win.title('AstroExpert | Explorador Estatístico de Exoplanetas (NASA TAP)')
        win.geometry('960x690')
        win.configure(bg=BG)

        header = tk.Frame(win, bg=BG)
        header.pack(fill='x', padx=26, pady=(18, 6))
        tk.Label(
            header,
            text='📊 Explorador Estatístico de Exoplanetas',
            bg=BG,
            fg=TEXT,
            font=(FONT_FAMILY, 18, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            header,
            text='Análise exploratória (EDA) em tempo real da tabela Planetary Systems Composite Parameters.',
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 9),
        ).pack(anchor='w', pady=(2, 0))

        status = tk.StringVar(value='Preparando consulta ao NASA Exoplanet Archive...')
        tk.Label(
            win, textvariable=status, bg=BG, fg=ACCENT, font=(FONT_FAMILY, 9, 'bold')
        ).pack(fill='x', padx=26, pady=(4, 0))

        area = tk.Frame(win, bg=BG)
        area.pack(fill='both', expand=True, padx=26, pady=12)

        rodape_eda = tk.Frame(win, bg=BG)
        rodape_eda.pack(fill='x', padx=26, pady=(0, 16))
        tk.Label(
            rodape_eda,
            text='Fonte: NASA Exoplanet Archive (serviço TAP oficial). Requer conexão com a internet.',
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 8),
        ).pack(side='left')

        self.botao(
            rodape_eda,
            '↻ ATUALIZAR DADOS',
            lambda: self._buscar_eda(win, area, status),
            True,
            largura=18,
            pady=6,
            font_size=8,
        ).pack(side='right')

        self._buscar_eda(win, area, status)

    def _buscar_eda(self, win, area, status):
        if not win.winfo_exists():
            return
        for child in area.winfo_children():
            child.destroy()
        tk.Label(
            area,
            text='Consultando servidores da NASA e processando registros...',
            bg=BG,
            fg=TEXT,
            font=(FONT_FAMILY, 11),
        ).pack(expand=True)
        status.set('Conectando ao NASA Exoplanet Archive...')

        def worker():
            try:
                query = (
                    'select pl_name, discoverymethod, disc_year, pl_rade, pl_bmasse '
                    'from pscomppars where pl_name is not null'
                )
                params = urlencode({'query': query, 'format': 'csv'})
                url = 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync?' + params
                request = Request(
                    url, headers={'User-Agent': 'AstroExpert-Academic-Project/1.7'}
                )
                with urlopen(request, timeout=60) as response:
                    raw = response.read().decode('utf-8-sig')
                rows = list(csv.DictReader(io.StringIO(raw)))
                records = []
                for row in rows:
                    name = (row.get('pl_name') or '').strip()
                    if not name:
                        continue
                    try:
                        year = (
                            int(float(row.get('disc_year')))
                            if row.get('disc_year')
                            else None
                        )
                    except (TypeError, ValueError):
                        year = None

                    def number(field):
                        try:
                            value = float(row.get(field))
                            return value if value == value else None
                        except (TypeError, ValueError):
                            return None

                    records.append(
                        {
                            'name': name,
                            'method': (row.get('discoverymethod') or 'Não informado').strip(),
                            'year': year,
                            'radius': number('pl_rade'),
                            'mass': number('pl_bmasse'),
                        }
                    )
                methods_count = Counter(
                    x['method'] for x in records if x['method'] != 'Não informado'
                )
                years_count = Counter(x['year'] for x in records if x['year'] is not None)
                radii = [x['radius'] for x in records if x['radius'] is not None]
                masses = [x['mass'] for x in records if x['mass'] is not None]
                result = {
                    'total': len(records),
                    'methods': methods_count,
                    'years': years_count,
                    'radii': radii,
                    'masses': masses,
                }
                if win.winfo_exists():
                    win.after(
                        0, lambda data=result: self._mostrar_eda(win, area, status, data)
                    )
            except Exception as exc:
                msg = str(exc)
                if win.winfo_exists():
                    win.after(0, lambda m=msg: self._erro_eda(win, area, status, m))

        threading.Thread(target=worker, daemon=True).start()

    def _erro_eda(self, win, area, status, mensagem):
        if not win.winfo_exists():
            return
        for child in area.winfo_children():
            child.destroy()
        status.set('Falha na sincronização com a base externa.')
        card_erro = self.criar_card(area, padx=24, pady=24)
        card_erro.pack(expand=True)
        tk.Label(
            card_erro,
            text='Não foi possível consultar os dados da NASA',
            bg=PANEL,
            fg=WARNING,
            font=(FONT_FAMILY, 14, 'bold'),
        ).pack(pady=(0, 8))
        tk.Label(
            card_erro, text=mensagem, bg=PANEL, fg=TEXT, wraplength=720, justify='center'
        ).pack(pady=6)
        tk.Label(
            card_erro,
            text='Verifique sua conexão com a internet e tente novamente. O sistema especialista continua operando normalmente offline.',
            bg=PANEL,
            fg=MUTED,
            wraplength=720,
        ).pack(pady=(6, 0))

    def _mostrar_eda(self, win, area, status, data):
        if not win.winfo_exists():
            return
        for child in area.winfo_children():
            child.destroy()
        status.set(f"✓ Sincronização concluída: {data['total']:,} exoplanetas catalogados.")

        cards = tk.Frame(area, bg=BG)
        cards.pack(fill='x', pady=(0, 12))
        kpis = [
            ('EXOPLANETAS ANALISADOS', f"{data['total']:,}", ACCENT),
            ('MÉTODOS IDENTIFICADOS', str(len(data['methods'])), SUCCESS),
            ('ANOS COM DESCOBERTAS', str(len(data['years'])), ACCENT_ALT),
        ]
        for label, value, cor in kpis:
            card = self.criar_card(cards, padx=16, pady=12)
            card.pack(side='left', fill='both', expand=True, padx=5)
            tk.Label(
                card, text=label, bg=PANEL, fg=MUTED, font=(FONT_FAMILY, 8, 'bold')
            ).pack(anchor='w')
            tk.Label(
                card, text=value, bg=PANEL, fg=cor, font=(FONT_FAMILY, 20, 'bold')
            ).pack(anchor='w', pady=(2, 0))

        stats = self.criar_card(area, padx=16, pady=12)
        stats.pack(fill='x', pady=(0, 10))
        tk.Label(
            stats,
            text='Estatística Descritiva (Parâmetros Planetários)',
            bg=PANEL,
            fg=ACCENT,
            font=(FONT_FAMILY, 10, 'bold'),
        ).pack(anchor='w', pady=(0, 6))

        for label, values in [
            ('Raio (R terrestre)', data['radii']),
            ('Massa (M terrestre)', data['masses']),
        ]:
            if values:
                text = (
                    f'{label}:  n={len(values):,}  |  média={statistics.mean(values):.2f}  |  '
                    f'mediana={statistics.median(values):.2f}  |  mín={min(values):.2f}  |  '
                    f'máx={max(values):.2f}'
                )
            else:
                text = f'{label}: sem dados numéricos válidos'
            tk.Label(
                stats, text=text, bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 9), anchor='w'
            ).pack(fill='x', pady=3)

        charts = tk.Frame(area, bg=BG)
        charts.pack(fill='both', expand=True, pady=4)
        self._grafico_eda(
            charts,
            'Principais Métodos de Descoberta',
            data['methods'].most_common(7),
            ACCENT,
        )
        self._grafico_eda(
            charts,
            'Descobertas por Ano (Últimos 10 anos)',
            sorted(data['years'].items())[-10:],
            ACCENT_ALT,
        )

        tk.Label(
            area,
            text=(
                'Interpretação: os gráficos refletem os registros catalogados na base consultada e '
                'dependem do viés observacional dos telescópios. Valores ausentes foram desconsiderados.'
            ),
            bg=BG,
            fg=MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=880,
            justify='left',
        ).pack(fill='x', pady=(6, 0))

    @staticmethod
    def _grafico_eda(parent, title, items, bar_color=ACCENT):
        frame = tk.Frame(
            parent,
            bg=PANEL,
            padx=12,
            pady=10,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        frame.pack(side='left', fill='both', expand=True, padx=5)

        tk.Label(
            frame,
            text=title,
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 10, 'bold'),
        ).pack(anchor='w', pady=(0, 6))

        canvas = tk.Canvas(
            frame, width=410, height=215, bg=INPUT_BG, highlightthickness=1, highlightbackground=BORDER
        )
        canvas.pack(fill='both', expand=True)

        if not items:
            canvas.create_text(
                205, 107, text='Dados insuficientes', fill=MUTED, font=(FONT_FAMILY, 9)
            )
            return

        max_value = max(v for _, v in items) or 1
        left, top, bottom = 36, 22, 48
        plot_h = 215 - top - bottom
        plot_w = 410 - left - 14
        gap = plot_w / len(items)
        bar_w = min(30, gap * 0.60)

        # Linhas de grade horizontais sutis
        for frac in (0.25, 0.5, 0.75, 1.0):
            gy = top + plot_h * (1 - frac)
            canvas.create_line(left, gy, 396, gy, fill='#132238', dash=(2, 2))

        canvas.create_line(left, top, left, top + plot_h, fill=BORDER, width=1)
        canvas.create_line(left, top + plot_h, 396, top + plot_h, fill=BORDER, width=1)

        for i, (label, value) in enumerate(items):
            x = left + gap * (i + 0.5)
            bh = value / max_value * (plot_h - 8)
            y = top + plot_h - bh

            canvas.create_rectangle(
                x - bar_w / 2,
                y,
                x + bar_w / 2,
                top + plot_h,
                fill=bar_color,
                outline='',
            )
            canvas.create_text(
                x,
                max(10, y - 8),
                text=str(value),
                fill=TEXT,
                font=(FONT_FAMILY, 7, 'bold'),
            )
            name = str(label)
            if len(name) > 11:
                name = name[:10] + '…'
            canvas.create_text(
                x,
                top + plot_h + 8,
                text=name,
                anchor='n',
                fill=MUTED,
                font=(FONT_FAMILY, 7),
            )

    def nova_analise(self):
        self.resultado = None
        self.mostrar_formulario()
        if self.campo_nome is not None:
            self.campo_nome.delete(0, tk.END)


if __name__ == '__main__':
    root = tk.Tk()
    app = AstroExpertApp(root)
    root.mainloop()
