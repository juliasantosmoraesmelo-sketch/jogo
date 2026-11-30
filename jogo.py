import itertools
import math
import os
import random
import pygame

pygame.init()
LARGURA, ALTURA = 1280, 720
janela = pygame.display.set_mode((LARGURA, ALTURA))
pygame.display.set_caption("Meu jogo")
relogio = pygame.time.Clock()

PASTA = os.path.dirname(os.path.abspath(__file__))

# ---------- Fonte pixel art ----------
def achar_fonte_pixel():
    """Procura na pasta do jogo um arquivo .ttf/.otf com 'pix32' no nome."""
    for nome in os.listdir(PASTA):
        n = nome.lower()
        if "pix32" in n and n.endswith((".ttf", ".otf")):
            return os.path.join(PASTA, nome)
    return None

CAMINHO_FONTE = achar_fonte_pixel()
if CAMINHO_FONTE is None:
    print("Fonte Pix32 não encontrada na pasta do jogo: usando uma fonte provisória.")

def criar_fonte(tamanho):
    if CAMINHO_FONTE:
        return pygame.font.Font(CAMINHO_FONTE, tamanho)
    return pygame.font.SysFont("couriernew", tamanho, bold=True)

# Tamanhos das letras (se achar grande ou pequeno demais, mude estes números)
fonte_micro = criar_fonte(12)
fonte_mini = criar_fonte(14)
fonte_peq = criar_fonte(16)
fonte = criar_fonte(20)
fonte_titulo = criar_fonte(24)
fonte_hud = criar_fonte(28)
fonte_hud_peq = criar_fonte(20)

# Ajuste para o lugar da tela do monitor (o cenário desenhado acompanha este retângulo)
TELA_PC = pygame.Rect(340, 140, 600, 380)

# Mude para True se quiser usar as suas imagens no lugar das desenhadas pelo código
USAR_ESCRITORIO_PNG = False   # escritorio.png
USAR_TELA_PNG = False         # tela_fundo.png

TAM_APP = 48                  # tamanho dos quadrados dos aplicativos
BARRA_H = 28                  # altura da barra de tarefas

BRANCO = (255, 255, 255)
VERDE = (60, 200, 90)
VERMELHO = (220, 60, 60)
COR_PAINEL = (40, 44, 56)
COR_BORDA = (90, 100, 120)
COR_HOVER = (70, 110, 190)
SOMBRA = (20, 12, 40)

# ---------- Regras do jogo ----------
JORNADA_MIN = 480          # 8h às 12h e 13h às 17h = 8h de trabalho
DIAS_TOTAIS = 5
ENERGIA_DIA1 = 100         # energia no começo do dia 1
ENERGIA_SONO = 100         # ao dormir (de um dia para o outro) o jogador recupera 100%
ENERGIA_DESLOCAMENTO = 20  # e perde 20% no começo de cada dia para chegar ao trabalho
ENERGIA_MAX = 150          # teto da energia acumulada (também vale para a passagem de dia)
CAFE_A_CADA_MIN = 120      # um café a cada 2h trabalhadas
CAFE_PCT = 2.5             # energia ganha por café
CAFES_MAX_DIA = 4
PONTOS_DESAFIO = 10        # pontos internos de um desafio: 10 = 100% do problema, 5 = 50%
PONTUACAO_VITORIA = 75     # precisa de 75% ou mais (pontuação total escondida) para vencer

# Quanto cada problema vale no jogo inteiro quando está 100% concluído.
# (A soma de todos passa de 100, mas o total é limitado a 100.)
PESO_DIFICULDADE = {"Baixa": 4, "Média": 8, "Alta": 14, "Crítica": 18}

# Custo de cada dificuldade: (horas gastas, % de energia gasta)
CUSTO_DIFICULDADE = {"Baixa": (2, 40), "Média": (3, 50), "Alta": (5, 70), "Crítica": (6, 110)}

# Moedas ganhas com o problema 100% resolvido (50% resolvido = metade das moedas)
MOEDAS_DIFICULDADE = {"Baixa": 20, "Média": 40, "Alta": 70, "Crítica": 100}

def hora_atual(minutos):
    """Converte minutos trabalhados em horário: 8h-12h, pausa, 13h-17h."""
    if minutos <= 240:                   # manhã
        total = 8 * 60 + minutos
    else:                                # tarde (pula o almoço)
        total = 13 * 60 + (minutos - 240)
    return f"{total // 60:02d}:{total % 60:02d}"

def formatar_duracao(horas):
    total = int(round(horas * 60))
    h, m = divmod(total, 60)
    if h and m:
        return f"{h}h{m:02d}"
    if h:
        return f"{h}h"
    return f"{m} min"

def fmt_pct(valor):
    """37.5 -> '37,5' | 40.0 -> '40'"""
    if abs(valor - round(valor)) < 1e-9:
        return str(int(round(valor)))
    return f"{valor:.1f}".replace(".", ",")

# ---------- Itens da loja (Shop) ----------
ENERGIA_SONO_CAMA = 120            # com a cama, dormir recupera 120% em vez de 100%
ENERGIA_DESLOCAMENTO_BIKE = 10     # com a bicicleta, o caminho gasta 10% em vez de 20%
ENERGETICO_PCT = 10                # o energético recupera 10% na hora
ALMOCO_PCT = 30                    # com a compra do mês, ganha 30% ao passar das 12h
MEIO_DIA_MIN = 240                 # 240 minutos trabalhados = 12:00

# compras permanentes que o jogador já fez
compras = {"cama": False, "bike": False, "mes": False}

def energia_novo_dia(energia):
    """Passagem de dia: dorme (+100%, ou +120% com a cama; no máximo 150% acumulados)
    e perde 20% para chegar ao trabalho (ou 10% com a bicicleta)."""
    sono = ENERGIA_SONO_CAMA if compras["cama"] else ENERGIA_SONO
    caminho = ENERGIA_DESLOCAMENTO_BIKE if compras["bike"] else ENERGIA_DESLOCAMENTO
    return max(0, min(ENERGIA_MAX, energia + sono) - caminho)

def calcular_escolha(minutos, energia, cafes_dia, tempo_h, custo, almoco=0):
    """Aplica o gasto de um desafio. 'almoco' = energia ganha se o desafio passar das 12h.
    Retorna (minutos, energia, cafes_dia, cafes_novos, fim_do_dia, ganhou_almoco)."""
    antes = minutos
    minutos = min(JORNADA_MIN, minutos + round(tempo_h * 60))
    # café só conta em múltiplos de 2h trabalhadas (5h conta como 4h), máximo 4 por dia
    cafes_total = min(CAFES_MAX_DIA, minutos // CAFE_A_CADA_MIN)
    cafes_novos = cafes_total - cafes_dia
    energia = min(ENERGIA_MAX, energia + cafes_novos * CAFE_PCT)
    ganhou_almoco = almoco > 0 and antes < MEIO_DIA_MIN <= minutos
    if ganhou_almoco:
        energia = min(ENERGIA_MAX, energia + almoco)
    energia = max(0, energia - custo)
    fim_do_dia = energia <= 0 or minutos >= JORNADA_MIN   # o que vier primeiro
    return minutos, energia, cafes_total, cafes_novos, fim_do_dia, ganhou_almoco
# ---------- fim das regras ----------

# ---------- Problemas e desafios (edite aqui) ----------
# Os textos de "descricao" são provisórios.
# O tempo e a energia de cada desafio vêm da dificuldade (CUSTO_DIFICULDADE, lá em cima).
BUGS = [
    {"nome": "Segurança bancária",
     "descricao": "Descrição provisória: falhas que expõem dados bancários dos clientes."},
    {"nome": "Falhas em transações financeiras",
     "descricao": "Descrição provisória: transações que falham ou são duplicadas."},
    {"nome": "Sobrecargas do sistema",
     "descricao": "Descrição provisória: o sistema trava com muitos acessos ao mesmo tempo."},
    {"nome": "Perda de dados",
     "descricao": "Descrição provisória: informações somem após falhas ou quedas."},
    {"nome": "Falha na comunicação",
     "descricao": "Descrição provisória: mensagens entre os módulos não chegam."},
]

# bug = posição do problema na lista acima | correta = posição da alternativa certa (0=A, 1=B, 2=C, 3=D)
# pontos = quanto o jogador já ganhou neste desafio (0 = nada, 5 = só a pergunta, 10 = pergunta + minigame)
DESAFIOS = [
    {"num": 1, "bug": 0, "tema": "Autenticação", "dificuldade": "Baixa",
     "minigame": "Proteja a colmeia",
     "enunciado": "Durante o desenvolvimento de um sistema, um programador precisa garantir que somente usuários autorizados consigam acessar determinadas funcionalidades. Qual mecanismo deve ser implementado?",
     "alternativas": ["Cache, para armazenar informações temporariamente.",
                      "Autenticação, para verificar a identidade do usuário.",
                      "Backup, para recuperar informações perdidas.",
                      "Compilação, para transformar o código-fonte em um programa executável."],
     "correta": 1, "pontos": 0},
    {"num": 2, "bug": 1, "tema": "Validação de dados", "dificuldade": "Baixa",
     "minigame": "Entrega de pólen",
     "enunciado": "Um desenvolvedor está criando uma função para cadastrar clientes. Como ele pode impedir que o sistema aceite informações obrigatórias em branco?",
     "alternativas": ["Utilizando validação de entrada.",
                      "Aumentando a memória do computador.",
                      "Alterando a interface gráfica.",
                      "Criando um backup automático."],
     "correta": 0, "pontos": 0},
    {"num": 3, "bug": 2, "tema": "Cache e otimização", "dificuldade": "Média",
     "minigame": "Organizando a colmeia",
     "enunciado": "Um sistema está apresentando lentidão porque realiza consultas repetidas ao banco de dados para buscar as mesmas informações. Qual técnica pode ajudar a melhorar o desempenho?",
     "alternativas": ["Refatoração de nomes de variáveis.",
                      "Exclusão de funcionalidades.",
                      "Implementação de cache.",
                      "Aumento da quantidade de usuários."],
     "correta": 2, "pontos": 0},
    {"num": 4, "bug": 3, "tema": "Testes de regressão", "dificuldade": "Média",
     "minigame": "Repare a colmeia",
     "enunciado": "Um desenvolvedor modificou uma função que já estava funcionando corretamente. Como ele pode verificar se a alteração não prejudicou outras funcionalidades do sistema?",
     "alternativas": ["Realizando somente testes visuais.",
                      "Executando testes de regressão.",
                      "Excluindo a função antiga.",
                      "Reiniciando o servidor."],
     "correta": 1, "pontos": 0},
    {"num": 5, "bug": 4, "tema": "APIs", "dificuldade": "Média",
     "minigame": "Conectando a colmeia",
     "enunciado": "Dois sistemas precisam trocar informações, mas foram desenvolvidos utilizando linguagens de programação diferentes. Qual solução permite essa comunicação de maneira padronizada?",
     "alternativas": ["Utilizar uma API com uma interface de comunicação definida.",
                      "Desenvolver os dois sistemas obrigatoriamente na mesma linguagem.",
                      "Armazenar os códigos-fonte em uma única pasta.",
                      "Desativar os protocolos de comunicação."],
     "correta": 0, "pontos": 0},
    {"num": 6, "bug": 1, "tema": "Controle de concorrência", "dificuldade": "Alta",
     "minigame": "Fluxo de abelhas",
     "enunciado": "Dois usuários tentam modificar simultaneamente o mesmo registro no banco de dados. Como o sistema pode evitar que uma alteração sobrescreva indevidamente a outra?",
     "alternativas": ["Desativando o banco de dados temporariamente.",
                      "Utilizando controle de concorrência, como bloqueio de registros ou controle de versão.",
                      "Duplicando todos os registros automaticamente.",
                      "Removendo a validação das operações."],
     "correta": 1, "pontos": 0},
    {"num": 7, "bug": 3, "tema": "Integridade e propriedades ACID", "dificuldade": "Alta",
     "minigame": "Reconstruindo o transporte",
     "enunciado": "Após uma falha durante uma operação, o banco de dados apresenta informações parcialmente atualizadas. Qual propriedade das transações ACID ajuda a evitar esse problema?",
     "alternativas": ["Disponibilidade.",
                      "Modularidade.",
                      "Atomicidade.",
                      "Usabilidade."],
     "correta": 2, "pontos": 0},
    {"num": 8, "bug": 4, "tema": "Circuit Breaker", "dificuldade": "Alta",
     "minigame": "Bloqueando a falha",
     "enunciado": "Um serviço externo utilizado pelo software fica indisponível frequentemente. O sistema continua tentando realizar requisições, aumentando a sobrecarga e prejudicando outras funcionalidades. Qual solução é mais adequada?",
     "alternativas": ["Implementar o padrão Circuit Breaker, interrompendo temporariamente chamadas ao serviço indisponível.",
                      "Aumentar indefinidamente o número de requisições.",
                      "Remover todos os mecanismos de tratamento de erros.",
                      "Reiniciar o sistema a cada requisição malsucedida."],
     "correta": 0, "pontos": 0},
    {"num": 9, "bug": 0, "tema": "Hash e proteção de senhas", "dificuldade": "Crítica",
     "minigame": "Cofre secreto",
     "enunciado": "Um desenvolvedor identificou que o sistema armazena senhas de usuários diretamente no banco de dados, em texto puro. Qual é a solução tecnicamente mais adequada?",
     "alternativas": ["Apenas ocultar as senhas na interface do sistema.",
                      "Criptografar o banco de dados inteiro, mantendo as senhas em texto puro na aplicação.",
                      "Armazenar as senhas utilizando uma função de hash apropriada para senhas, com salt individual.",
                      "Transformar as senhas em números inteiros antes de armazená-las."],
     "correta": 2, "pontos": 0},
    {"num": 10, "bug": 2, "tema": "Arquitetura modular", "dificuldade": "Crítica",
     "minigame": "Reorganizando a colmeia",
     "enunciado": "Um sistema monolítico está apresentando dificuldades para lidar com o aumento de usuários. Sua arquitetura possui funcionalidades muito dependentes umas das outras, dificultando a manutenção e a escalabilidade. Qual abordagem pode ajudar a resolver esse problema?",
     "alternativas": ["Concentrar ainda mais funcionalidades em um único módulo.",
                      "Adotar uma arquitetura modular, com componentes independentes e responsabilidades bem definidas, avaliando a possibilidade de distribuir serviços conforme a necessidade.",
                      "Remover os testes automatizados para acelerar o desenvolvimento.",
                      "Duplicar o código-fonte de todas as funcionalidades."],
     "correta": 1, "pontos": 0},
]

# aplica o tempo (tempo_h) e a energia de cada desafio de acordo com a dificuldade
for _d in DESAFIOS:
    _d["tempo_h"], _d["energia"] = CUSTO_DIFICULDADE[_d["dificuldade"]]

def pontuacao_total():
    """Pontuação do jogo inteiro (ESCONDIDA do jogador), de 0 a 100.
    Cada problema vale o seu peso: 100% do problema = peso inteiro, 50% = metade do peso."""
    total = sum(PESO_DIFICULDADE[d["dificuldade"]] * d["pontos"] / PONTOS_DESAFIO for d in DESAFIOS)
    return min(100.0, total)           # passou de 100? conta como 100

def moedas_total():
    """Moedas do jogador: calculadas a partir dos pontos de cada desafio.
    100% do problema = moedas inteiras, 50% = metade. Refazer um desafio nunca duplica moedas."""
    total = sum(MOEDAS_DIFICULDADE[d["dificuldade"]] * d["pontos"] / PONTOS_DESAFIO for d in DESAFIOS)
    return int(round(total))

moedas_gastas = 0          # moedas já gastas na loja

def moedas_disponiveis():
    """Moedas que o jogador pode usar: as ganhas nos desafios menos as gastas na loja."""
    return moedas_total() - moedas_gastas

def pode_fazer(d, minutos, energia):
    """O desafio só pode ser feito se couber no tempo que resta e na energia atual."""
    cabe_tempo = minutos + round(d["tempo_h"] * 60) <= JORNADA_MIN
    return cabe_tempo and energia >= d["energia"]

def motivo_bloqueio(d, minutos, energia):
    if minutos + round(d["tempo_h"] * 60) > JORNADA_MIN:
        return "Sem tempo suficiente hoje."
    if energia < d["energia"]:
        return "Sem energia suficiente."
    return None
# ---------- fim dos problemas e desafios ----------

# ---------- Imagens (troque pelos seus arquivos) ----------
def carregar(caminho, tamanho=None):
    try:
        img = pygame.image.load(os.path.join(PASTA, caminho)).convert_alpha()
        return pygame.transform.smoothscale(img, tamanho) if tamanho else img
    except FileNotFoundError:
        return None  # sem imagem: o código usa o desenho feito por código

# ---------- Pixel art feita por código ----------
def criar_icone(mapa, paleta, escala):
    """Transforma um desenho em texto (uma letra = um pixel) numa imagem ampliada."""
    h, w = len(mapa), len(mapa[0])
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y, linha in enumerate(mapa):
        for x, letra in enumerate(linha):
            if letra in paleta:
                surf.set_at((x, y), paleta[letra])
    return pygame.transform.scale(surf, (w * escala, h * escala))

MAPA_MOEDA = [
    "..BBBB..",
    ".BYYYYB.",
    "BYYWYYYB",
    "BYWYYYYB",
    "BYWYYYYB",
    "BYYYYYYB",
    ".BYYYYB.",
    "..BBBB..",
]
PAL_MOEDA = {"B": (150, 95, 10), "Y": (250, 200, 50), "W": (255, 245, 170)}

MAPA_RELOGIO = [
    "..OOOOO..",
    ".OWWWWWO.",
    "OWWWHWWWO",
    "OWWWHWWWO",
    "OWWWHHHWO",
    "OWWWWWWWO",
    "OWWWWWWWO",
    ".OWWWWWO.",
    "..OOOOO..",
]
PAL_RELOGIO = {"O": (160, 170, 190), "W": (235, 235, 240), "H": (40, 40, 60)}

MAPA_RAIO = [
    "..YYY.",
    ".YYY..",
    "YYY...",
    "YYYYY.",
    "..YY..",
    ".YY...",
    "YY....",
]
PAL_RAIO = {"Y": (255, 220, 60)}

MAPA_BUG = [
    "..K.....K..",
    "...K...K...",
    "....KKK....",
    "..KRRKRRK..",
    "KKKRRKRRKKK",
    "..KRKKKRK..",
    "KKKRRKRRKKK",
    "..KRRKRRK..",
    "KKKRRKRRKKK",
    "...KRKRK...",
    "....KKK....",
]
PAL_BUG = {"K": (25, 25, 30), "R": (205, 50, 50)}

MAPA_CARRINHO = [
    "PPP.........",
    "..P.........",
    "..PPPPPPPPPP",
    "..PPLPLPLPP.",
    "...PLPLPLPP.",
    "...PLPLPLP..",
    "....PLPLPP..",
    "...PPPPPPPP.",
    "....PP..PP..",
    "....PP..PP..",
]
PAL_CARRINHO = {"P": (110, 40, 170), "L": (200, 150, 240)}

MAPA_PASTA = [
    "OOO.....",
    "OOOOOOOO",
    "YYYYYYYY",
    "YYYYYYYY",
    "YYYYYYYY",
    "YYYYYYYY",
]
PAL_PASTA = {"O": (200, 140, 40), "Y": (250, 200, 70)}

MAPA_EMAIL = [
    "WWWWWWWW",
    "WKWWWWKW",
    "WWKWWKWW",
    "WWWKKWWW",
    "WWWWWWWW",
    "WWWWWWWW",
]
PAL_EMAIL = {"W": (245, 245, 250), "K": (110, 110, 130)}

MAPA_GLOBO = [
    "..BBBB..",
    ".BBGGBB.",
    "BBGGBBBB",
    "BGGBBGGB",
    "BBBBGGBB",
    "BBGBBBBB",
    ".BBBGBB.",
    "..BBBB..",
]
PAL_GLOBO = {"B": (60, 130, 230), "G": (90, 200, 110)}

MAPA_START = [
    "RRR.GGG",
    "RRR.GGG",
    "RRR.GGG",
    ".......",
    "BBB.YYY",
    "BBB.YYY",
    "BBB.YYY",
]
PAL_START = {"R": (230, 80, 80), "G": (90, 200, 100), "B": (80, 140, 230), "Y": (250, 210, 70)}

MAPA_CAFE = [
    "...S..S...",
    "..S..S....",
    ".WWWWWWW..",
    ".WCCCCCW..",
    ".WWWWWWWWW",
    ".WWWWWWW.W",
    ".WWWWWWWWW",
    "..WWWWWW..",
    ".PPPPPPPP.",
]
PAL_CAFE = {"S": (225, 225, 240), "W": (245, 245, 250), "C": (120, 66, 32), "P": (150, 150, 170)}

# --- personagens dos minigames da colmeia (todos olhando para a direita) ---
MAPA_ABELHA = [
    "..WWW......",
    ".WWWWW.....",
    "..YYKYYKK..",
    ".YYYKYYKYKK",
    "..YYKYYKK..",
    "...K..K....",
]
PAL_ABELHA = {"K": (30, 25, 20), "Y": (250, 200, 50), "W": (215, 238, 255)}

MAPA_VESPA = [
    "..WW.......",
    ".WWWW......",
    "OOKOKOKRR..",
    "OOOKOKOKRRK",
    "OOKOKOKRR..",
    "...K..K....",
]
PAL_VESPA = {"O": (225, 100, 35), "K": (30, 20, 20), "R": (200, 40, 40), "W": (190, 190, 205)}

MAPA_BESOURO = [
    "..GGGGGG...",
    ".GGGGKGGG..",
    ".GGGGKGGGKK",
    ".GGGGKGGGKK",
    "..GGGGGG...",
    "..K.K.K.K..",
]
PAL_BESOURO = {"G": (60, 110, 70), "K": (20, 20, 25)}

MAPA_CORACAO = [
    ".RR.RR.",
    "RRRRRRR",
    "RRRRRRR",
    ".RRRRR.",
    "..RRR..",
    "...R...",
]
PAL_CORACAO = {"R": (230, 60, 80)}
PAL_CORACAO_VAZIO = {"R": (70, 74, 90)}

# ícones do HUD
icone_moeda = criar_icone(MAPA_MOEDA, PAL_MOEDA, 4)
icone_relogio = criar_icone(MAPA_RELOGIO, PAL_RELOGIO, 3)
icone_relogio_p = criar_icone(MAPA_RELOGIO, PAL_RELOGIO, 2)
icone_raio = criar_icone(MAPA_RAIO, PAL_RAIO, 3)
# ícones dos aplicativos
icone_bug = criar_icone(MAPA_BUG, PAL_BUG, 3)
icone_carrinho = criar_icone(MAPA_CARRINHO, PAL_CARRINHO, 3)
icone_pasta = criar_icone(MAPA_PASTA, PAL_PASTA, 4)
icone_email = criar_icone(MAPA_EMAIL, PAL_EMAIL, 4)
icone_globo = criar_icone(MAPA_GLOBO, PAL_GLOBO, 4)
# ícones pequenos da barra de tarefas
icone_start = criar_icone(MAPA_START, PAL_START, 2)
icone_pasta_p = criar_icone(MAPA_PASTA, PAL_PASTA, 2)
icone_email_p = criar_icone(MAPA_EMAIL, PAL_EMAIL, 2)
icone_globo_p = criar_icone(MAPA_GLOBO, PAL_GLOBO, 2)
# café
icone_cafe = criar_icone(MAPA_CAFE, PAL_CAFE, 3)

# --- itens da loja ---
MAPA_CAMA = [
    "BB..............",
    "BB..............",
    "BBWWWW..........",
    "BBWWWWYYYYYYYYYY",
    "BBYYYYYYYYYYYYYY",
    "BBYYYYYYYYYYYYYY",
    "BBOOOOOOOOOOOOOO",
    "BBBBBBBBBBBBBBBB",
    "BB............BB",
    "BB............BB",
]
PAL_CAMA = {"B": (120, 72, 36), "W": (245, 245, 250), "Y": (250, 210, 60), "O": (215, 165, 35)}

MAPA_ENERGETICO = [
    ".SSSSSS.",
    "LBBBBBBB",
    "LBBBBBYB",
    "LBBBBYYB",
    "LBBBYYBB",
    "LBBYYYYB",
    "LBBBBYYB",
    "LBBBYYBB",
    "LBBBYBBB",
    "LBBBBBBB",
    "LWWWWWWW",
    "LBBBBBBB",
    ".SSSSSS.",
]
PAL_ENERGETICO = {"S": (170, 175, 190), "L": (110, 160, 240), "B": (40, 90, 200),
                  "Y": (255, 220, 60), "W": (230, 235, 245)}

def criar_icone_bicicleta(escala):
    """Bicicleta elétrica desenhada em baixa resolução e ampliada (pixel art)."""
    m = pygame.Surface((22, 14), pygame.SRCALPHA)
    pneu, quadro, escuro = (40, 40, 50), (60, 190, 120), (30, 30, 40)
    pygame.draw.circle(m, pneu, (5, 9), 4, 1)
    pygame.draw.circle(m, pneu, (17, 9), 4, 1)
    for a, b in [((5, 9), (10, 9)), ((10, 9), (13, 4)), ((13, 4), (8, 4)), ((8, 4), (5, 9)),
                 ((8, 4), (10, 9)), ((13, 4), (17, 9)), ((13, 4), (14, 1))]:
        pygame.draw.line(m, quadro, a, b)
    pygame.draw.line(m, escuro, (8, 4), (7, 2))          # canote
    pygame.draw.line(m, escuro, (5, 2), (9, 2))          # banco
    pygame.draw.line(m, escuro, (14, 1), (16, 1))        # guidão
    pygame.draw.rect(m, (250, 210, 60), (8, 5, 3, 2))    # bateria
    return pygame.transform.scale(m, (22 * escala, 14 * escala))

def criar_icone_prato(escala):
    """Prato de comida desenhado em baixa resolução e ampliado (pixel art)."""
    m = pygame.Surface((18, 11), pygame.SRCALPHA)
    pygame.draw.ellipse(m, (190, 195, 205), (0, 2, 18, 9))
    pygame.draw.ellipse(m, (245, 245, 250), (2, 3, 14, 7))
    pygame.draw.ellipse(m, (150, 85, 40), (9, 4, 5, 3))          # carne
    for p in [(4, 5), (5, 4), (5, 6), (6, 5), (4, 6)]:            # salada
        m.set_at(p, (80, 180, 80))
    pygame.draw.rect(m, (240, 140, 40), (10, 7, 3, 1))           # cenoura
    m.set_at((7, 7), (220, 60, 60))                               # tomate
    m.set_at((6, 7), (220, 60, 60))
    return pygame.transform.scale(m, (18 * escala, 11 * escala))

icone_cama = criar_icone(MAPA_CAMA, PAL_CAMA, 5)
icone_bicicleta = criar_icone_bicicleta(4)
icone_energetico = criar_icone(MAPA_ENERGETICO, PAL_ENERGETICO, 6)
icone_prato = criar_icone_prato(5)
icone_moeda_p = criar_icone(MAPA_MOEDA, PAL_MOEDA, 2)
# minigames da colmeia
icone_coracao = criar_icone(MAPA_CORACAO, PAL_CORACAO, 3)
icone_coracao_vazio = criar_icone(MAPA_CORACAO, PAL_CORACAO_VAZIO, 3)
SPRITES_DIR = {"abelha": criar_icone(MAPA_ABELHA, PAL_ABELHA, 4),
               "vespa": criar_icone(MAPA_VESPA, PAL_VESPA, 4),
               "besouro": criar_icone(MAPA_BESOURO, PAL_BESOURO, 4)}
SPRITES_ESQ = {k: pygame.transform.flip(v, True, False) for k, v in SPRITES_DIR.items()}

def criar_cenario():
    """Desenha o escritório em baixa resolução (320x180) e amplia 4x: efeito pixel art."""
    m = pygame.Surface((320, 180))

    def r(x, y, w, h, cor):
        pygame.draw.rect(m, cor, (x, y, w, h))

    # posição do monitor (em pixels pequenos), calculada a partir de TELA_PC
    T = pygame.Rect(TELA_PC.x // 4, TELA_PC.y // 4, TELA_PC.w // 4, TELA_PC.h // 4)
    corpo = pygame.Rect(T.left - 6, T.top - 6, T.width + 12, T.height + 17)
    mesa_y = corpo.bottom + 4
    cx = corpo.centerx

    # --- parede ---
    m.fill((138, 160, 184))
    for x in range(0, 320, 16):
        r(x, 0, 1, mesa_y, (130, 152, 177))
    r(0, mesa_y - 34, 320, 34, (98, 118, 146))        # parte de baixo da parede
    r(0, mesa_y - 35, 320, 2, (190, 200, 212))        # friso

    # --- janela ---
    r(8, 40, 54, 62, (232, 232, 238))
    r(11, 43, 48, 56, (124, 192, 236))
    r(14, 48, 10, 3, (255, 255, 255))
    r(17, 46, 6, 2, (255, 255, 255))
    r(40, 52, 9, 3, (255, 255, 255))
    r(13, 84, 7, 15, (78, 108, 148))
    r(22, 78, 9, 21, (66, 96, 138))
    r(38, 82, 8, 17, (78, 108, 148))
    r(47, 76, 10, 23, (66, 96, 138))
    r(34, 43, 2, 56, (232, 232, 238))
    r(11, 69, 48, 2, (232, 232, 238))
    r(6, 102, 58, 3, (200, 200, 208))                 # parapeito

    # --- quadro com uma joaninha ---
    r(258, 40, 38, 48, (74, 52, 40))
    r(260, 42, 34, 44, (242, 236, 214))
    r(262, 45, 30, 4, (60, 100, 180))
    preto = (30, 30, 30)
    r(275, 54, 1, 3, preto)
    r(279, 54, 1, 3, preto)
    r(276, 57, 3, 3, preto)
    r(274, 60, 7, 10, (200, 50, 50))
    r(276, 62, 1, 1, preto)
    r(278, 65, 1, 1, preto)
    r(276, 67, 1, 1, preto)
    for ly in (62, 65, 68):
        r(271, ly, 3, 1, preto)
        r(281, ly, 3, 1, preto)
    r(262, 74, 30, 1, (150, 150, 150))
    r(262, 77, 24, 1, (150, 150, 150))
    r(262, 80, 28, 1, (150, 150, 150))

    # --- mesa ---
    r(0, mesa_y, 320, 20, (166, 112, 66))
    for x in range(0, 320, 40):
        r(x, mesa_y, 1, 20, (146, 96, 55))
    r(0, mesa_y, 320, 1, (196, 140, 86))
    r(0, mesa_y + 20, 320, 3, (112, 72, 40))
    r(0, mesa_y + 23, 320, 180 - (mesa_y + 23), (97, 62, 36))
    for gx in (16, 214):                              # gavetas
        fy = mesa_y + 25
        r(gx, fy, 90, 8, (112, 74, 44))
        r(gx, fy, 90, 1, (130, 90, 56))
        r(gx + 40, fy + 3, 10, 2, (205, 175, 90))

    # --- monitor ---
    pygame.draw.rect(m, (58, 60, 70), corpo)
    r(corpo.left, corpo.top, corpo.width, 1, (104, 108, 120))
    r(corpo.left, corpo.top, 1, corpo.height, (104, 108, 120))
    r(corpo.left, corpo.bottom - 1, corpo.width, 1, (30, 32, 40))
    r(corpo.right - 1, corpo.top, 1, corpo.height, (30, 32, 40))
    r(T.left - 2, T.top - 2, T.width + 4, T.height + 4, (12, 12, 16))
    r(corpo.right - 12, corpo.bottom - 7, 3, 2, (80, 220, 100))   # luzinha
    r(cx - 5, corpo.bottom - 7, 10, 3, (92, 96, 108))             # logo
    r(cx - 10, corpo.bottom, 20, mesa_y + 2 - corpo.bottom, (46, 48, 56))  # pescoço
    r(cx - 25, mesa_y + 2, 50, 4, (46, 48, 56))                   # base
    r(cx - 25, mesa_y + 2, 50, 1, (90, 94, 106))
    r(cx - 27, mesa_y + 6, 54, 2, (120, 80, 48))                  # sombra

    # --- teclado ---
    kx, ky = cx - 42, mesa_y + 8
    r(kx, ky, 84, 9, (205, 205, 212))
    r(kx, ky + 9, 84, 1, (120, 120, 130))
    for fila in range(2):
        for col in range(20):
            r(kx + 2 + col * 4, ky + 1 + fila * 4, 3, 3, (150, 150, 160))

    # --- mouse e mousepad ---
    r(cx + 55, mesa_y + 6, 22, 12, (52, 56, 72))
    r(cx + 62, mesa_y + 8, 7, 9, (215, 215, 222))
    r(cx + 62, mesa_y + 11, 7, 1, (150, 150, 160))

    # --- caneca de café ---
    mx, my = cx - 62, mesa_y + 7
    r(mx, my, 7, 8, (235, 235, 240))
    r(mx, my, 7, 1, (90, 50, 30))
    r(mx + 7, my + 2, 2, 4, (235, 235, 240))
    r(mx + 7, my + 3, 1, 2, (166, 112, 66))
    r(mx + 2, my - 4, 1, 2, (245, 245, 250))
    r(mx + 4, my - 6, 1, 2, (245, 245, 250))

    # --- planta ---
    px = 262
    r(px + 5, mesa_y - 4, 1, 12, (50, 120, 60))
    r(px, mesa_y - 6, 5, 3, (70, 160, 80))
    r(px + 6, mesa_y - 9, 6, 3, (70, 160, 80))
    r(px + 1, mesa_y - 1, 4, 2, (70, 160, 80))
    r(px + 6, mesa_y, 5, 2, (70, 160, 80))
    r(px - 1, mesa_y + 8, 12, 2, (210, 115, 75))
    r(px, mesa_y + 10, 10, 7, (190, 95, 60))

    # --- luminária ---
    r(34, mesa_y + 13, 12, 3, (60, 60, 68))
    r(39, mesa_y + 1, 2, 12, (60, 60, 68))
    r(33, mesa_y - 3, 14, 5, (235, 200, 70))
    r(35, mesa_y + 2, 10, 1, (255, 235, 140))

    return pygame.transform.scale(m, (LARGURA, ALTURA))

def criar_papel_de_parede():
    """Arte da área de trabalho do computador: pôr do sol em pixel art."""
    w, h = TELA_PC.w // 4, TELA_PC.h // 4
    m = pygame.Surface((w, h))

    # céu em faixas
    faixas = [(36, 28, 84), (52, 36, 100), (72, 44, 114), (96, 52, 124),
              (128, 62, 130), (168, 76, 128), (210, 98, 118), (240, 136, 110)]
    alt = h // len(faixas) + 1
    for i, cor in enumerate(faixas):
        pygame.draw.rect(m, cor, (0, i * alt, w, alt))

    # estrelas e nuvens
    for (x, y) in [(10, 6), (28, 14), (44, 5), (62, 12), (90, 7), (112, 15),
                   (130, 6), (140, 22), (20, 26), (100, 28), (76, 20)]:
        m.set_at((x, y), (255, 255, 255))
    pygame.draw.rect(m, (200, 110, 150), (14, 42, 18, 2))
    pygame.draw.rect(m, (200, 110, 150), (20, 40, 8, 2))
    pygame.draw.rect(m, (200, 110, 150), (108, 46, 20, 2))
    pygame.draw.rect(m, (200, 110, 150), (114, 44, 9, 2))

    # sol
    pygame.draw.circle(m, (240, 150, 110), (75, 70), 15)
    pygame.draw.circle(m, (255, 214, 130), (75, 70), 12)

    # montanhas
    pygame.draw.polygon(m, (84, 44, 120), [(0, h), (0, 74), (18, 64), (36, 72), (58, 62),
                                           (80, 74), (104, 60), (128, 70), (w, 62), (w, h)])
    pygame.draw.polygon(m, (44, 26, 78), [(0, h), (0, 84), (24, 76), (50, 84), (78, 78),
                                          (108, 86), (134, 78), (w, 84), (w, h)])
    return pygame.transform.scale(m, TELA_PC.size)

fundo_cenario = carregar("escritorio.png", (LARGURA, ALTURA)) if USAR_ESCRITORIO_PNG else None
if fundo_cenario is None:
    fundo_cenario = criar_cenario()
fundo_tela = carregar("tela_fundo.png", TELA_PC.size) if USAR_TELA_PNG else None
if fundo_tela is None:
    fundo_tela = criar_papel_de_parede()
img_cursor = carregar("cursor.png")
img_icone = carregar("icone_bugs.png", (TAM_APP, TAM_APP))  # opcional: seu inseto

# ---------- Cursor virtual ----------
def posicao_virtual():
    x, y = pygame.mouse.get_pos()
    x = max(TELA_PC.left, min(x, TELA_PC.right - 1))
    y = max(TELA_PC.top, min(y, TELA_PC.bottom - 1))
    return x, y

# ---------- Funções de desenho auxiliares ----------
def desenhar_texto(surf, fnt, s, cor, pos, ancora="topleft", sombra=None):
    """Escreve texto sem suavização (visual pixel art). 'ancora' diz qual ponto do texto fica em 'pos'."""
    img = fnt.render(s, False, cor)
    rect = img.get_rect()
    setattr(rect, ancora, pos)
    if sombra:
        surf.blit(fnt.render(s, False, sombra), rect.move(2, 2))
    surf.blit(img, rect)
    return rect

def fonte_que_cabe(texto, largura, *fontes):
    """Escolhe a primeira fonte (da maior para a menor) em que o texto cabe na largura."""
    for f in fontes:
        if f.size(texto)[0] <= largura:
            return f
    return fontes[-1]

def quebrar_texto(texto, fnt, largura):
    linhas, atual = [], ""
    for palavra in texto.split():
        teste = (atual + " " + palavra).strip()
        if fnt.size(teste)[0] <= largura:
            atual = teste
        else:
            linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas

def desenhar_check(surf, rect):
    x, y = rect.topleft
    pygame.draw.lines(surf, VERDE, False,
                      [(x + 4, y + 11), (x + 9, y + 17), (x + 18, y + 5)], 3)

def desenhar_x(surf, rect, cor, margem=5, largura=3):
    pygame.draw.line(surf, cor, (rect.left + margem, rect.top + margem),
                     (rect.right - margem, rect.bottom - margem), largura)
    pygame.draw.line(surf, cor, (rect.left + margem, rect.bottom - margem),
                     (rect.right - margem, rect.top + margem), largura)

def desenhar_botao_fechar(surf, rect, cursor):
    cor = (170, 50, 50) if rect.collidepoint(cursor) else (95, 60, 65)
    pygame.draw.rect(surf, cor, rect)
    desenhar_x(surf, rect, BRANCO, margem=7, largura=2)

def desenhar_botao(surf, rect, texto, cursor, fnt=None,
                   cor=(60, 100, 180), cor_hover=(80, 130, 220)):
    fnt = fnt or fonte
    pygame.draw.rect(surf, cor_hover if rect.collidepoint(cursor) else cor, rect)
    pygame.draw.rect(surf, BRANCO, rect, width=2)
    desenhar_texto(surf, fnt, texto, BRANCO, rect.center, "center")

def desenhar_painel(surf, rect):
    pygame.draw.rect(surf, (20, 22, 30), rect.move(4, 4))       # sombra
    pygame.draw.rect(surf, (30, 34, 46), rect)
    pygame.draw.rect(surf, (120, 130, 150), rect, width=3)

# ---------- Posições dos elementos ----------
AREA = pygame.Rect(TELA_PC.x, TELA_PC.y, TELA_PC.w, TELA_PC.h - BARRA_H)  # acima da barra de tarefas
BARRA = pygame.Rect(TELA_PC.x, TELA_PC.bottom - BARRA_H, TELA_PC.w, BARRA_H)

# aplicativos na tela do computador
ICONE = pygame.Rect(0, 0, TAM_APP, TAM_APP)                # Bugs (no meio)
ICONE.center = (AREA.centerx, AREA.centery - 14)
COL_X = [TELA_PC.left + 24, TELA_PC.left + 24 + 80]        # colunas 1 e 2 (esquerda)
LIN_Y = [TELA_PC.top + 16, TELA_PC.top + 16 + 84]          # fileiras 1 e 2
ICONE_SHOP = pygame.Rect(TELA_PC.right - 24 - TAM_APP, LIN_Y[0], TAM_APP, TAM_APP)
APPS_DECOR = [  # (nome, posição, cor do quadrado, ícone) - só decoração por enquanto
    ("Docs", pygame.Rect(COL_X[0], LIN_Y[0], TAM_APP, TAM_APP), (70, 90, 150), icone_pasta),
    ("Email", pygame.Rect(COL_X[0], LIN_Y[1], TAM_APP, TAM_APP), (200, 90, 90), icone_email),
    ("Web", pygame.Rect(COL_X[1], LIN_Y[0], TAM_APP, TAM_APP), (235, 235, 240), icone_globo),
]
COR_BUGS = (200, 200, 205)
COR_SHOP = (240, 120, 180)   # rosa

DIA_PAINEL = pygame.Rect(TELA_PC.right - 12 - 108, BARRA.top - 8 - 28, 108, 28)
CAFE_PAINEL = pygame.Rect(0, 0, 76, 64)
CAFE_PAINEL.center = (TELA_PC.right - 46, AREA.centery)

LISTA = pygame.Rect(0, 0, 440, 330)
LISTA.center = AREA.center
FECHAR_LISTA = pygame.Rect(LISTA.right - 34, LISTA.top + 10, 24, 24)

DETALHE = pygame.Rect(0, 0, 480, 320)
DETALHE.center = AREA.center
FECHAR_DETALHE = pygame.Rect(DETALHE.right - 34, DETALHE.top + 10, 24, 24)
BOTAO_SELECIONAR = pygame.Rect(0, 0, 160, 40)
BOTAO_SELECIONAR.centerx = DETALHE.centerx
BOTAO_SELECIONAR.bottom = DETALHE.bottom - 16

# janela da pergunta e do minigame (ocupa quase toda a tela do computador)
JANELA_P = pygame.Rect(AREA.x + 8, AREA.y + 8, AREA.w - 16, AREA.h - 16)
FECHAR_P = pygame.Rect(JANELA_P.right - 34, JANELA_P.top + 10, 24, 24)
VOLTAR_P = pygame.Rect(JANELA_P.left + 16, JANELA_P.bottom - 38, 90, 28)
MINIGAME_P = pygame.Rect(JANELA_P.right - 16 - 170, JANELA_P.bottom - 38, 170, 28)
BOTAO_CONCLUIR = pygame.Rect(0, 0, 280, 40)
BOTAO_CONCLUIR.center = (JANELA_P.centerx, JANELA_P.centery + 10)
BOTAO_SAIR = pygame.Rect(0, 0, 280, 40)
BOTAO_SAIR.center = (JANELA_P.centerx, JANELA_P.centery + 62)

PAINEL_TEMPO = pygame.Rect(16, 16, 250, 80)
BOTAO_PAUSE = pygame.Rect(LARGURA - 16 - 48, 16, 48, 48)                 # pause, no canto
PAINEL_MOEDAS = pygame.Rect(BOTAO_PAUSE.left - 10 - 150, 16, 150, 48)     # moedas, ao lado do pause

COR_DIFICULDADE = {"Baixa": (110, 200, 120), "Média": (240, 210, 90),
                   "Alta": (240, 150, 70), "Crítica": (235, 80, 80)}

def rect_linha(i):
    return pygame.Rect(LISTA.left + 12, LISTA.top + 48 + i * 28, LISTA.width - 24, 26)

# ---------- Desenho dentro da tela do computador ----------
def desenhar_app(surf, rect, nome, cor, icone, cursor, imagem=None):
    pygame.draw.rect(surf, SOMBRA, rect.move(3, 3))
    if imagem:
        surf.blit(imagem, rect.topleft)
    else:
        fundo = tuple(min(255, c + 25) for c in cor) if rect.collidepoint(cursor) else cor
        pygame.draw.rect(surf, fundo, rect)
        pygame.draw.rect(surf, (30, 20, 60), rect, width=2)
        surf.blit(icone, icone.get_rect(center=rect.center))
    desenhar_texto(surf, fonte_peq, nome, BRANCO, (rect.centerx, rect.bottom + 12), "center", sombra=SOMBRA)

def desenhar_barra_tarefas(surf):
    pygame.draw.rect(surf, (24, 22, 48), BARRA)
    pygame.draw.rect(surf, (110, 100, 160), (BARRA.left, BARRA.top, BARRA.width, 2))
    x = BARRA.left + 10
    for icone in (icone_start, icone_globo_p, icone_pasta_p, icone_email_p):
        surf.blit(icone, icone.get_rect(midleft=(x, BARRA.centery + 1)))
        x += icone.get_width() + 14

def desenhar_indicador_dia(surf, dia):
    desenhar_painel(surf, DIA_PAINEL)
    desenhar_texto(surf, fonte_hud_peq, f"Dia {dia}/{DIAS_TOTAIS}", BRANCO, DIA_PAINEL.center, "center")

def desenhar_cafe(surf, pct):
    p = CAFE_PAINEL
    desenhar_painel(surf, p)
    surf.blit(icone_cafe, icone_cafe.get_rect(midtop=(p.centerx, p.top + 8)))
    desenhar_texto(surf, fonte_peq, f"+{fmt_pct(pct)}%", (130, 235, 140),
                   (p.centerx, p.bottom - 12), "center")

def desenhar_toast(surf, texto, verde=False):
    """Aviso curto no topo da tela do computador: vermelho (erro) ou verde (compra, almoço)."""
    fundo, borda = ((40, 110, 60), (120, 220, 140)) if verde else ((120, 45, 45), (235, 120, 120))
    fnt = fonte_que_cabe(texto, AREA.width - 40, fonte_peq, fonte_mini, fonte_micro)
    img = fnt.render(texto, False, BRANCO)
    r = img.get_rect(midtop=(AREA.centerx, AREA.top + 8)).inflate(24, 14)
    pygame.draw.rect(surf, fundo, r)
    pygame.draw.rect(surf, borda, r, width=2)
    surf.blit(img, img.get_rect(center=r.center))

# ---------- Loja (Shop) ----------
# id: "cama", "bike" e "mes" são permanentes (só 1 vez); "energetico" é consumível (várias vezes)
LOJA = [
    {"id": "cama", "nome": "Cama", "preco": 120, "permanente": True, "icone": icone_cama,
     "descricao": "Uma cama confortável para recuperar suas energias e começar o próximo dia com disposição.",
     "efeito": f"Permanente: ao dormir, recupera {ENERGIA_SONO_CAMA}% de energia em vez de {ENERGIA_SONO}%. Só pode comprar uma.",
     "comprado": "Cama comprada! Agora você recupera mais energia ao dormir."},
    {"id": "bike", "nome": "Bicicleta elétrica", "preco": 80, "permanente": True, "icone": icone_bicicleta,
     "descricao": "Economize energia no caminho para o trabalho! Com essa bicicleta, seu caminho será muito menos cansativo.",
     "efeito": f"Permanente: o caminho gasta {ENERGIA_DESLOCAMENTO_BIKE}% de energia em vez de {ENERGIA_DESLOCAMENTO}%. Só pode comprar uma.",
     "comprado": "Bicicleta comprada! O caminho para o trabalho ficou mais leve."},
    {"id": "energetico", "nome": "Energético", "preco": 25, "permanente": False, "icone": icone_energetico,
     "descricao": "Precisa de um gás extra? Recupere parte da sua energia e continue trabalhando!",
     "efeito": f"Consumível: usado na hora, recupera {ENERGETICO_PCT}% de energia. Pode comprar várias vezes.",
     "comprado": f"Energético! +{ENERGETICO_PCT}% de energia."},
    {"id": "mes", "nome": "Compra do mês", "preco": 150, "permanente": True, "icone": icone_prato,
     "descricao": "Abasteça sua casa com alimentos e mantimentos essenciais para manter sua rotina e recuperar suas energias.",
     "efeito": f"Permanente: todo dia, ao passar das 12h, você ganha {ALMOCO_PCT}% de energia. Só pode comprar uma vez.",
     "comprado": "Compra do mês feita! Todo dia, depois das 12h, você ganha energia."},
]

SHOP = pygame.Rect(0, 0, 540, 300)
SHOP.midtop = (AREA.centerx, AREA.top + 36)
FECHAR_SHOP = pygame.Rect(SHOP.right - 34, SHOP.top + 10, 24, 24)
SHOP_DET = pygame.Rect(0, 0, 500, 290)
SHOP_DET.midtop = (AREA.centerx, AREA.top + 46)
FECHAR_DET_SHOP = pygame.Rect(SHOP_DET.right - 34, SHOP_DET.top + 10, 24, 24)
BOTAO_COMPRAR = pygame.Rect(0, 0, 180, 40)
BOTAO_COMPRAR.midbottom = (SHOP_DET.centerx, SHOP_DET.bottom - 16)

def rect_item_shop(i):
    lado = 104
    espaco = (SHOP.width - 32 - 4 * lado) // 3
    return pygame.Rect(SHOP.left + 16 + i * (lado + espaco), SHOP.top + 64, lado, lado)

def ja_comprado(item):
    return item["permanente"] and compras[item["id"]]

def motivo_nao_compra(item, moedas, energia):
    """Por que o item não pode ser comprado agora (ou None se pode)."""
    if ja_comprado(item):
        return "Você já tem este item."
    if moedas < item["preco"]:
        return "Moedas insuficientes."
    if item["id"] == "energetico" and energia >= ENERGIA_MAX:
        return "Sua energia já está no máximo."
    return None

def desenhar_preco(surf, preco, pos, ancora="midleft", fnt=None):
    """Moedinha + preço. 'pos' é onde fica o conjunto (ancorado pelo lado esquerdo ou pelo centro)."""
    fnt = fnt or fonte_peq
    txt = f"{preco} moedas"
    larg = icone_moeda_p.get_width() + 6 + fnt.size(txt)[0]
    x = pos[0] - larg // 2 if ancora == "center" else pos[0]
    surf.blit(icone_moeda_p, icone_moeda_p.get_rect(midleft=(x, pos[1])))
    desenhar_texto(surf, fnt, txt, (255, 225, 90), (x + icone_moeda_p.get_width() + 6, pos[1]), "midleft")

def desenhar_shop(surf, cursor, moedas):
    desenhar_painel(surf, SHOP)
    desenhar_texto(surf, fonte_titulo, "Shop", (255, 225, 90), (SHOP.left + 16, SHOP.top + 12))
    desenhar_botao_fechar(surf, FECHAR_SHOP, cursor)
    # moedas do jogador (ao lado do X)
    r = desenhar_texto(surf, fonte, str(moedas), (255, 225, 90), (FECHAR_SHOP.left - 14, FECHAR_SHOP.centery), "midright")
    surf.blit(icone_moeda_p, icone_moeda_p.get_rect(midright=(r.left - 6, FECHAR_SHOP.centery)))
    pygame.draw.line(surf, COR_BORDA, (SHOP.left + 12, SHOP.top + 46), (SHOP.right - 12, SHOP.top + 46), 1)

    for i, item in enumerate(LOJA):
        q = rect_item_shop(i)
        hover = q.collidepoint(cursor)
        pygame.draw.rect(surf, SOMBRA, q.move(3, 3))
        pygame.draw.rect(surf, (70, 80, 110) if hover else (55, 60, 78), q)
        pygame.draw.rect(surf, BRANCO if hover else (120, 130, 150), q, width=2)
        surf.blit(item["icone"], item["icone"].get_rect(center=q.center))
        fnt_n = fonte_que_cabe(item["nome"], q.width + 20, fonte_peq, fonte_mini, fonte_micro)
        desenhar_texto(surf, fnt_n, item["nome"], BRANCO, (q.centerx, q.bottom + 14), "center")
        if ja_comprado(item):
            desenhar_texto(surf, fonte_mini, "Comprado", VERDE, (q.centerx, q.bottom + 36), "center")
        else:
            desenhar_preco(surf, item["preco"], (q.centerx, q.bottom + 36), "center", fonte_mini)

    desenhar_texto(surf, fonte_mini, "Clique em um item para ver os detalhes.", (170, 175, 190),
                   (SHOP.centerx, SHOP.bottom - 22), "center")

def desenhar_detalhe_shop(surf, cursor, item, moedas, energia):
    desenhar_painel(surf, SHOP_DET)
    desenhar_botao_fechar(surf, FECHAR_DET_SHOP, cursor)

    # foto do produto (canto superior esquerdo) e preço embaixo dela
    foto = pygame.Rect(SHOP_DET.left + 16, SHOP_DET.top + 16, 110, 110)
    pygame.draw.rect(surf, (55, 60, 78), foto)
    pygame.draw.rect(surf, (120, 130, 150), foto, width=2)
    surf.blit(item["icone"], item["icone"].get_rect(center=foto.center))
    desenhar_preco(surf, item["preco"], (foto.centerx, foto.bottom + 16), "center")

    # nome, tipo, descrição e efeito (ao lado da foto)
    x = foto.right + 16
    larg = SHOP_DET.right - 16 - x
    fnt_t = fonte_que_cabe(item["nome"], FECHAR_DET_SHOP.left - 12 - x, fonte_titulo, fonte, fonte_peq)
    desenhar_texto(surf, fnt_t, item["nome"], BRANCO, (x, SHOP_DET.top + 14))
    tipo = "Compra permanente" if item["permanente"] else "Item consumível"
    desenhar_texto(surf, fonte_mini, tipo, (130, 200, 250) if item["permanente"] else (240, 180, 90),
                   (x, SHOP_DET.top + 44))
    limite = BOTAO_COMPRAR.top - 28                 # o texto não pode invadir o botão
    for fnt in (fonte_peq, fonte_mini, fonte_micro):
        passo = fnt.get_linesize() + 2
        l_desc = quebrar_texto(item["descricao"], fnt, larg)
        l_efeito = quebrar_texto(item["efeito"], fnt, larg)
        if SHOP_DET.top + 66 + (len(l_desc) + len(l_efeito)) * passo + 8 <= limite:
            break
    y = SHOP_DET.top + 66
    for linha in l_desc:
        desenhar_texto(surf, fnt, linha, BRANCO, (x, y))
        y += passo
    y += 8
    for linha in l_efeito:
        desenhar_texto(surf, fnt, linha, (255, 225, 90), (x, y))
        y += passo

    # botão comprar
    motivo = motivo_nao_compra(item, moedas, energia)
    if motivo:
        desenhar_texto(surf, fonte_peq, motivo, VERDE if ja_comprado(item) else VERMELHO,
                       (SHOP_DET.centerx, BOTAO_COMPRAR.top - 14), "center")
        desenhar_botao(surf, BOTAO_COMPRAR, "Comprado" if ja_comprado(item) else "Comprar", cursor,
                       cor=(70, 74, 88), cor_hover=(70, 74, 88))
    else:
        desenhar_botao(surf, BOTAO_COMPRAR, "Comprar", cursor, cor=(50, 140, 80), cor_hover=(70, 175, 100))

# ---------- Desenho das janelas ----------
def desenhar_lista(surf, cursor, minutos, energia):
    pygame.draw.rect(surf, COR_PAINEL, LISTA)
    pygame.draw.rect(surf, COR_BORDA, LISTA, width=2)
    desenhar_texto(surf, fonte_titulo, "Lista de bugs", BRANCO, (LISTA.left + 16, LISTA.top + 10))
    desenhar_botao_fechar(surf, FECHAR_LISTA, cursor)
    pygame.draw.line(surf, COR_BORDA, (LISTA.left + 12, LISTA.top + 42),
                     (LISTA.right - 12, LISTA.top + 42), 1)

    for i, d in enumerate(DESAFIOS):
        linha = rect_linha(i)
        if linha.collidepoint(cursor):
            pygame.draw.rect(surf, COR_HOVER, linha)

        resolvido = d["pontos"] >= PONTOS_DESAFIO
        bloqueado = (not resolvido) and not pode_fazer(d, minutos, energia)
        pct = round(100 * d["pontos"] / PONTOS_DESAFIO)      # % do problema (0, 50 ou 100)

        caixa = pygame.Rect(linha.left + 6, linha.centery - 11, 22, 22)
        pygame.draw.rect(surf, (25, 28, 36), caixa)
        pygame.draw.rect(surf, BRANCO, caixa, width=2)
        if resolvido:
            desenhar_check(surf, caixa)
        else:
            desenhar_x(surf, caixa, VERMELHO)

        pct_rect = desenhar_texto(surf, fonte_peq, f"{pct}%", VERDE if resolvido else BRANCO,
                                  (linha.right - 8, linha.centery), "midright")
        dif_rect = desenhar_texto(surf, fonte_mini, d["dificuldade"], COR_DIFICULDADE[d["dificuldade"]],
                                  (pct_rect.left - 12, linha.centery), "midright")

        titulo = f"{d['num']}. {d['tema']}"
        cor_nome = (120, 125, 140) if bloqueado else BRANCO
        largura_nome = dif_rect.left - 10 - (caixa.right + 10)
        fnt_nome = fonte_que_cabe(titulo, largura_nome, fonte_peq, fonte_mini, fonte_micro)
        desenhar_texto(surf, fnt_nome, titulo, cor_nome, (caixa.right + 10, linha.centery), "midleft")

def desenhar_detalhe(surf, cursor, idx, minutos, energia):
    d = DESAFIOS[idx]
    bug = BUGS[d["bug"]]
    pct = round(100 * d["pontos"] / PONTOS_DESAFIO)
    concluido = d["pontos"] >= PONTOS_DESAFIO
    motivo = None if concluido else motivo_bloqueio(d, minutos, energia)

    pygame.draw.rect(surf, (45, 50, 64), DETALHE)
    pygame.draw.rect(surf, COR_BORDA, DETALHE, width=2)
    desenhar_botao_fechar(surf, FECHAR_DETALHE, cursor)

    pct_rect = desenhar_texto(surf, fonte_titulo, f"{pct}%", VERDE if concluido else BRANCO,
                              (FECHAR_DETALHE.left - 12, DETALHE.top + 14), "topright")
    titulo = f"Desafio {d['num']}: {d['tema']}"
    fnt_titulo = fonte_que_cabe(titulo, pct_rect.left - 12 - (DETALHE.left + 16),
                                fonte_titulo, fonte, fonte_peq)
    desenhar_texto(surf, fnt_titulo, titulo, BRANCO, (DETALHE.left + 16, DETALHE.top + 14))

    desenhar_texto(surf, fonte, f"Nível de dificuldade: {d['dificuldade']}",
                   COR_DIFICULDADE[d["dificuldade"]], (DETALHE.left + 16, DETALHE.top + 50))
    desenhar_texto(surf, fonte_peq, f"Problema: {bug['nome']}", (200, 200, 210),
                   (DETALHE.left + 16, DETALHE.top + 80))

    y = DETALHE.top + 106
    passo = fonte_peq.get_linesize() + 4
    for linha in quebrar_texto(bug["descricao"], fonte_peq, DETALHE.width - 32):
        desenhar_texto(surf, fonte_peq, linha, BRANCO, (DETALHE.left + 16, y))
        y += passo

    y_info = DETALHE.top + 214
    desenhar_texto(surf, fonte, f"Tempo: {formatar_duracao(d['tempo_h'])}", BRANCO, (DETALHE.left + 16, y_info))
    desenhar_texto(surf, fonte_peq, f"Moedas: {MOEDAS_DIFICULDADE[d['dificuldade']]}", (255, 225, 90),
                   (DETALHE.centerx, y_info + 2), "midtop")
    desenhar_texto(surf, fonte, f"Energia: {d['energia']}", BRANCO, (DETALHE.right - 16, y_info), "topright")

    if motivo:
        desenhar_texto(surf, fonte_peq, motivo, VERMELHO, (DETALHE.centerx, DETALHE.top + 246), "center")

    if concluido:
        desenhar_botao(surf, BOTAO_SELECIONAR, "Concluído", cursor,
                       cor=(70, 74, 88), cor_hover=(70, 74, 88))
    elif motivo:
        desenhar_botao(surf, BOTAO_SELECIONAR, "Indisponível", cursor,
                       cor=(70, 74, 88), cor_hover=(70, 74, 88))
    else:
        # se já tem 50%, o jogador pode refazer para chegar a 100% (gasta tempo e energia de novo)
        desenhar_botao(surf, BOTAO_SELECIONAR, "Refazer" if d["pontos"] > 0 else "Selecionar", cursor)

# ---------- Tela de perguntas ----------
def montar_pergunta(d):
    """Quebra o enunciado e as alternativas em linhas e calcula onde cada coisa fica.
    Usa a maior fonte (16, 14 ou 12) em que tudo cabe dentro da janela."""
    larg = JANELA_P.width - 32
    topo = JANELA_P.top + 46
    base = JANELA_P.bottom - 46          # espaço reservado para a mensagem e os botões
    for fnt in (fonte_peq, fonte_mini, fonte_micro):
        passo = fnt.get_linesize() + 2
        linhas_enunciado = quebrar_texto(d["enunciado"], fnt, larg)
        y = topo + len(linhas_enunciado) * passo + 10
        retangulos, textos = [], []
        for alt in d["alternativas"]:
            linhas = quebrar_texto(alt, fnt, larg - 44)
            h = max(28, len(linhas) * passo + 10)
            retangulos.append(pygame.Rect(JANELA_P.left + 16, y, larg, h))
            textos.append(linhas)
            y += h + 6
        if y - 6 <= base:
            break
    return {"fonte": fnt, "passo": passo, "topo": topo, "enunciado": linhas_enunciado,
            "retangulos": retangulos, "textos": textos}

def desenhar_pergunta(surf, cursor, d, lay, erradas, acertou, escolhida):
    pygame.draw.rect(surf, COR_PAINEL, JANELA_P)
    pygame.draw.rect(surf, COR_BORDA, JANELA_P, width=2)
    desenhar_botao_fechar(surf, FECHAR_P, cursor)

    # cabeçalho: desafio e tema à esquerda, dificuldade à direita
    dif_rect = desenhar_texto(surf, fonte_peq, f"Dificuldade: {d['dificuldade']}",
                              COR_DIFICULDADE[d["dificuldade"]], (FECHAR_P.left - 12, JANELA_P.top + 14), "topright")
    titulo = f"Desafio {d['num']}: {d['tema']}"
    fnt_titulo = fonte_que_cabe(titulo, dif_rect.left - 12 - (JANELA_P.left + 16), fonte, fonte_peq, fonte_mini)
    desenhar_texto(surf, fnt_titulo, titulo, BRANCO, (JANELA_P.left + 16, JANELA_P.top + 10))
    pygame.draw.line(surf, COR_BORDA, (JANELA_P.left + 12, JANELA_P.top + 38),
                     (JANELA_P.right - 12, JANELA_P.top + 38), 1)

    # enunciado
    fnt, passo = lay["fonte"], lay["passo"]
    y = lay["topo"]
    for linha in lay["enunciado"]:
        desenhar_texto(surf, fnt, linha, BRANCO, (JANELA_P.left + 16, y))
        y += passo

    # alternativas (o gabarito só aparece depois de acertar)
    for i, (ret, linhas) in enumerate(zip(lay["retangulos"], lay["textos"])):
        if acertou and i == escolhida:
            cor = (40, 110, 60)
        elif i in erradas:
            cor = (120, 45, 45)
        elif not acertou and ret.collidepoint(cursor):
            cor = COR_HOVER
        else:
            cor = (55, 60, 78)
        pygame.draw.rect(surf, cor, ret)
        pygame.draw.rect(surf, (110, 120, 140), ret, width=2)
        caixa = pygame.Rect(ret.left + 6, ret.centery - 11, 22, 22)
        pygame.draw.rect(surf, (25, 28, 36), caixa)
        desenhar_texto(surf, fonte_peq, "ABCD"[i], BRANCO, caixa.center, "center")
        y = ret.centery - (len(linhas) * passo) // 2
        for linha in linhas:
            desenhar_texto(surf, fnt, linha, BRANCO, (ret.left + 38, y))
            y += passo

    # rodapé: voltar, mensagem e botão do minigame
    desenhar_botao(surf, VOLTAR_P, "Voltar", cursor, fnt=fonte_peq,
                   cor=(70, 74, 88), cor_hover=(95, 100, 118))
    if acertou:
        msg, cor_msg = "Acertou! Minigame liberado.", VERDE
        desenhar_botao(surf, MINIGAME_P, "Ir ao minigame", cursor, fnt=fonte_peq)
    elif erradas:
        msg, cor_msg = "Errou! Tente novamente.", VERMELHO
    else:
        msg, cor_msg = "Escolha uma alternativa.", (200, 200, 210)
    largura_msg = MINIGAME_P.left - 14 - (VOLTAR_P.right + 14)
    fnt_msg = fonte_que_cabe(msg, largura_msg, fonte_peq, fonte_mini, fonte_micro)
    desenhar_texto(surf, fnt_msg, msg, cor_msg, (VOLTAR_P.right + 14, VOLTAR_P.centery), "midleft")

# ---------- Minigame provisório (usado pelos desafios que ainda não têm minigame de verdade) ----------
def desenhar_minigame(surf, cursor, d):
    pygame.draw.rect(surf, COR_PAINEL, JANELA_P)
    pygame.draw.rect(surf, COR_BORDA, JANELA_P, width=2)
    titulo = f"Minigame {d['num']}: {d['minigame']}"
    fnt_titulo = fonte_que_cabe(titulo, JANELA_P.width - 32, fonte_titulo, fonte, fonte_peq)
    desenhar_texto(surf, fnt_titulo, titulo, (255, 225, 90), (JANELA_P.centerx, JANELA_P.top + 40), "center")
    desenhar_texto(surf, fonte, "Minigame em construção.", BRANCO,
                   (JANELA_P.centerx, JANELA_P.top + 96), "center")
    desenhar_texto(surf, fonte_peq, "Use os botões para testar a pontuação:", (200, 200, 210),
                   (JANELA_P.centerx, JANELA_P.top + 126), "center")
    desenhar_botao(surf, BOTAO_CONCLUIR, "Concluir minigame", cursor, fnt=fonte_peq)
    desenhar_botao(surf, BOTAO_SAIR, "Sair sem concluir", cursor, fnt=fonte_peq,
                   cor=(70, 74, 88), cor_hover=(95, 100, 118))
    desenhar_texto(surf, fonte_mini, "Concluir = 100% do problema  |  Sair = 50% do problema", (170, 175, 190),
                   (JANELA_P.centerx, BOTAO_SAIR.bottom + 24), "center")

# ======================================================================
# MINIGAME 1: PROTEJA A COLMEIA (Autenticação)
# Visitantes andam até a entrada da colmeia. O jogador compara a identificação
# de cada um com a lista de autorizados e clica em PERMITIR ou BLOQUEAR.
# ======================================================================
MG_TEMPO = 60.0            # segundos
MG_VIDAS = 3               # cada erro tira 1 vida
MG_PTS_ACERTO = 10         # pontos que aparecem no minigame (só enfeite)
MG_PTS_ERRO = 5
MG_AUTORIZADOS = 5         # quantos IDs na lista (e quantas abelhas autorizadas vêm)
MG_VEL_CHEGADA = 190       # pixels por segundo
MG_VEL_ENTRADA = 150
MG_VEL_EXPULSAO = 280

# áreas (tudo dentro de JANELA_P)
CENA = pygame.Rect(JANELA_P.left, JANELA_P.top + 34, JANELA_P.width, 220)
CENA_CHAO = CENA.top + 180           # topo da grama
CENA_LINHA = CENA.top + 162          # altura por onde os visitantes andam
PAINEL_MG = pygame.Rect(JANELA_P.left, CENA.bottom, JANELA_P.width, JANELA_P.bottom - CENA.bottom)

HIVE_X = CENA.left + 495             # centro da colmeia
PORTA_X = HIVE_X - 22                # centro da entrada
PORTAO_X = CENA.left + 395           # cancela
PARADA_X = CENA.left + 335           # onde o visitante espera a decisão

BOTAO_PERMITIR = pygame.Rect(0, 0, 170, 40)
BOTAO_PERMITIR.midtop = (JANELA_P.centerx - 100, PAINEL_MG.top + 28)
BOTAO_BLOQUEAR = pygame.Rect(0, 0, 170, 40)
BOTAO_BLOQUEAR.midtop = (JANELA_P.centerx + 100, PAINEL_MG.top + 28)
BOTAO_COMECAR = pygame.Rect(0, 0, 200, 40)
BOTAO_COMECAR.center = (JANELA_P.centerx, JANELA_P.top + 288)
BOTAO_CONTINUAR = pygame.Rect(0, 0, 220, 40)
BOTAO_CONTINUAR.center = (JANELA_P.centerx, JANELA_P.top + 226)

ESCURECER_MG = pygame.Surface((JANELA_P.width, JANELA_P.bottom - CENA.top))
ESCURECER_MG.fill((0, 0, 0))
ESCURECER_MG.set_alpha(150)
FLASH_MG = pygame.Surface(CENA.size)
FLASH_MG.fill((255, 40, 40))

def id_aleatorio(prefixo, usados):
    while True:
        s = f"{prefixo}-{random.randint(100, 999)}"
        if s not in usados:
            return s

def id_parecido(base, usados):
    """Cria um ID quase igual ao autorizado (muda 1 número) para confundir o jogador."""
    prefixo, num = base.split("-")
    for _ in range(100):
        d = list(num)
        i = random.randrange(3)
        d[i] = str((int(d[i]) + random.randint(1, 9)) % 10)
        s = prefixo + "-" + "".join(d)
        if s not in usados:
            return s
    return id_aleatorio(prefixo, usados)

def novo_visitante(ident, tipo, autorizado):
    return {"id": ident, "tipo": tipo, "autorizado": autorizado,
            "x": 0.0, "y": float(CENA_LINHA), "estado": "fila",
            "fase": random.uniform(0, 6.28), "decisao": None}

def criar_minigame_colmeia():
    """Sorteia a lista de autorizados e a fila de visitantes (muda a cada partida)."""
    autorizados = []
    while len(autorizados) < MG_AUTORIZADOS:
        s = f"ABE-{random.randint(100, 999)}"
        if s not in autorizados:
            autorizados.append(s)

    fila = [novo_visitante(s, "abelha", True) for s in autorizados]   # abelhas autorizadas
    usados = set(autorizados)
    for base in random.sample(autorizados, 2):                        # abelhas com ID quase igual
        s = id_parecido(base, usados)
        usados.add(s)
        fila.append(novo_visitante(s, "abelha", False))
    s = id_aleatorio("ABE", usados)                                   # abelha com ID desconhecido
    usados.add(s)
    fila.append(novo_visitante(s, "abelha", False))
    s = id_aleatorio("VES", usados)                                   # vespa
    usados.add(s)
    fila.append(novo_visitante(s, "vespa", False))
    s = id_aleatorio("BES", usados)                                   # besouro
    usados.add(s)
    fila.append(novo_visitante(s, "besouro", False))
    random.shuffle(fila)

    return {"fase": "intro",          # "intro" | "jogando" | "encerrando" | "fim"
            "tempo": MG_TEMPO, "vidas": MG_VIDAS, "pontos": 0, "decididos": 0,
            "autorizados": autorizados, "fila": fila, "proximo": 0, "ativos": [],
            "espera": 0.3, "relogio": 0.0,
            "msg": "", "msg_cor": BRANCO, "msg_ate": 0.0,
            "flash": 0.0, "pausa": 0.0, "resultado": None, "motivo": ""}

def visitante_pendente(mg):
    """Visitante que ainda espera a decisão do jogador (ou None)."""
    for v in mg["ativos"]:
        if v["estado"] in ("chegando", "esperando"):
            return v
    return None

def decidir_colmeia(mg, permitir):
    v = visitante_pendente(mg)
    if v is None or v["x"] < CENA.left + 10:      # ainda não apareceu na tela
        return
    correto = (permitir == v["autorizado"])
    v["decisao"] = permitir
    v["estado"] = "entrando" if permitir else "expulso"
    mg["decididos"] += 1
    if correto:
        mg["pontos"] += MG_PTS_ACERTO
        mg["msg"], mg["msg_cor"] = f"Correto! +{MG_PTS_ACERTO}", VERDE
    else:
        mg["pontos"] = max(0, mg["pontos"] - MG_PTS_ERRO)
        mg["vidas"] -= 1
        mg["msg"], mg["msg_cor"] = "Errado! -1 vida", VERMELHO
        mg["flash"] = 0.3
    mg["msg_ate"] = mg["relogio"] + 1.3

    if mg["vidas"] <= 0:
        mg["fase"], mg["pausa"] = "encerrando", 0.9
        mg["resultado"], mg["motivo"] = "perdeu", "A colmeia foi invadida!"
    elif mg["decididos"] >= len(mg["fila"]):
        mg["fase"], mg["pausa"] = "encerrando", 0.9
        mg["resultado"], mg["motivo"] = "venceu", "Todos os visitantes foram identificados!"

def atualizar_minigame_colmeia(mg, dt):
    dt = min(dt, 0.05)
    if mg["fase"] not in ("jogando", "encerrando"):
        return
    mg["relogio"] += dt
    mg["flash"] = max(0.0, mg["flash"] - dt)

    # movimento dos visitantes
    for v in mg["ativos"]:
        if v["estado"] == "chegando":
            v["x"] += MG_VEL_CHEGADA * dt
            if v["x"] >= PARADA_X:
                v["x"] = float(PARADA_X)
                v["estado"] = "esperando"
        elif v["estado"] == "entrando":
            v["x"] += MG_VEL_ENTRADA * dt
            if v["x"] >= PORTA_X:
                v["estado"] = "fim"
        elif v["estado"] == "expulso":
            v["x"] -= MG_VEL_EXPULSAO * dt
            v["y"] -= 100 * dt
            if v["x"] < CENA.left - 60:
                v["estado"] = "fim"
    mg["ativos"] = [v for v in mg["ativos"] if v["estado"] != "fim"]

    if mg["fase"] == "encerrando":
        mg["pausa"] -= dt
        if mg["pausa"] <= 0:
            mg["fase"] = "fim"
        return

    # relógio
    mg["tempo"] -= dt
    if mg["tempo"] <= 0:
        mg["tempo"] = 0.0
        mg["fase"] = "fim"
        mg["resultado"], mg["motivo"] = "perdeu", "O tempo acabou!"
        return

    # chegada do próximo visitante
    if visitante_pendente(mg) is None and mg["proximo"] < len(mg["fila"]):
        mg["espera"] -= dt
        if mg["espera"] <= 0:
            v = mg["fila"][mg["proximo"]]
            mg["proximo"] += 1
            v["x"] = CENA.left - 30.0
            v["estado"] = "chegando"
            mg["ativos"].append(v)
            mg["espera"] = 0.35

def clicar_minigame_colmeia(mg, cursor):
    """Trata o clique. Devolve None (continua) ou os pontos do desafio quando o minigame termina:
    PONTOS_DESAFIO (venceu = 100% do problema) ou PONTOS_DESAFIO // 2 (perdeu/desistiu = 50%)."""
    fase = mg["fase"]
    if fase == "encerrando":
        return None
    if fase == "fim":
        if BOTAO_CONTINUAR.collidepoint(cursor) or FECHAR_P.collidepoint(cursor):
            return PONTOS_DESAFIO if mg["resultado"] == "venceu" else PONTOS_DESAFIO // 2
        return None
    if FECHAR_P.collidepoint(cursor):                 # desistir
        return PONTOS_DESAFIO // 2
    if fase == "intro":
        if BOTAO_COMECAR.collidepoint(cursor):
            mg["fase"] = "jogando"
    elif fase == "jogando":
        if BOTAO_PERMITIR.collidepoint(cursor):
            decidir_colmeia(mg, True)
        elif BOTAO_BLOQUEAR.collidepoint(cursor):
            decidir_colmeia(mg, False)
    return None

# ---------- desenho do minigame da colmeia ----------
def desenhar_colmeia(surf):
    base = CENA_CHAO + 8
    larguras = [132, 124, 112, 96, 76, 50]
    cores = [(240, 185, 50), (215, 150, 35)]
    for i in range(len(larguras) - 1, -1, -1):          # de cima para baixo
        w = larguras[i]
        r = pygame.Rect(HIVE_X - w // 2, base - i * 26 - 34, w, 34)
        pygame.draw.ellipse(surf, cores[i % 2], r)
        pygame.draw.ellipse(surf, (150, 95, 10), r, width=2)
    pygame.draw.rect(surf, (150, 95, 10), (HIVE_X - 4, base - 5 * 26 - 34 - 6, 8, 8))
    porta = pygame.Rect(PORTA_X - 15, CENA_LINHA - 22, 30, 40)
    pygame.draw.ellipse(surf, (50, 30, 15), porta)
    pygame.draw.ellipse(surf, (120, 75, 20), porta, width=3)

def desenhar_portao(surf, aberto):
    x = PORTAO_X - 4
    if aberto:
        pygame.draw.rect(surf, (200, 200, 205), (x, CENA_CHAO - 8, 8, 8))
        return
    topo = CENA_LINHA - 30
    for k, y in enumerate(range(topo, CENA_CHAO, 8)):
        cor = (220, 60, 60) if k % 2 == 0 else (240, 240, 245)
        pygame.draw.rect(surf, cor, (x, y, 8, min(8, CENA_CHAO - y)))
    pygame.draw.rect(surf, (60, 60, 70), (x, topo, 8, CENA_CHAO - topo), width=1)

def desenhar_etiqueta(surf, v, cx, cy):
    img = fonte_mini.render(v["id"], False, BRANCO)
    r = img.get_rect().inflate(12, 6)
    r.midbottom = (cx, cy - 16)
    if v["decisao"] is True:
        borda = (90, 200, 110)
    elif v["decisao"] is False:
        borda = (230, 90, 90)
    else:
        borda = (200, 200, 210)
    pygame.draw.rect(surf, (25, 28, 36), r)
    pygame.draw.rect(surf, borda, r, width=2)
    surf.blit(img, img.get_rect(center=r.center))

def desenhar_cena_colmeia(surf, mg):
    clip_ant = surf.get_clip()
    surf.set_clip(CENA.clip(clip_ant))

    # céu
    cores_ceu = [(104, 180, 238), (124, 193, 242), (146, 206, 246), (170, 218, 248), (192, 229, 250)]
    alt = (CENA_CHAO - CENA.top) // len(cores_ceu) + 1
    for i, cor in enumerate(cores_ceu):
        pygame.draw.rect(surf, cor, (CENA.left, CENA.top + i * alt, CENA.width, alt))
    for (nx, ny, nw) in [(250, 50, 56), (330, 84, 40)]:      # nuvens
        pygame.draw.rect(surf, (245, 250, 255), (CENA.left + nx, CENA.top + ny, nw, 10))
        pygame.draw.rect(surf, (245, 250, 255), (CENA.left + nx + 8, CENA.top + ny - 6, nw - 20, 8))

    # grama
    pygame.draw.rect(surf, (88, 160, 72), (CENA.left, CENA_CHAO, CENA.width, CENA.bottom - CENA_CHAO))
    pygame.draw.rect(surf, (120, 190, 90), (CENA.left, CENA_CHAO, CENA.width, 3))
    for gx in range(CENA.left, CENA.right, 28):
        pygame.draw.rect(surf, (74, 140, 62), (gx, CENA_CHAO + 14, 14, 3))
        pygame.draw.rect(surf, (74, 140, 62), (gx + 14, CENA_CHAO + 28, 14, 3))

    desenhar_colmeia(surf)
    desenhar_portao(surf, any(v["estado"] == "entrando" for v in mg["ativos"]))

    # visitantes
    for v in mg["ativos"]:
        sprites = SPRITES_ESQ if v["estado"] == "expulso" else SPRITES_DIR
        spr = sprites[v["tipo"]]
        balanco = math.sin(mg["relogio"] * 8 + v["fase"]) * 3
        x, y = int(v["x"]), int(v["y"])
        pygame.draw.ellipse(surf, (64, 128, 54), (x - 16, CENA_CHAO + 4, 32, 8))   # sombra
        surf.blit(spr, spr.get_rect(center=(x, int(y + balanco))))
        desenhar_etiqueta(surf, v, x, y)

    # lista de autorizados
    ids = mg["autorizados"]
    larg = max(fonte_mini.size("Autorizados")[0], max(fonte_mini.size(s)[0] for s in ids)) + 24
    painel = pygame.Rect(CENA.left + 8, CENA.top + 6, larg, 8 + 16 + len(ids) * 16 + 6)
    pygame.draw.rect(surf, (30, 34, 46), painel)
    pygame.draw.rect(surf, (120, 130, 150), painel, width=2)
    desenhar_texto(surf, fonte_mini, "Autorizados", (255, 225, 90), (painel.left + 10, painel.top + 6))
    for i, s in enumerate(ids):
        yy = painel.top + 26 + i * 16
        pygame.draw.rect(surf, VERDE, (painel.left + 10, yy + 5, 4, 4))
        desenhar_texto(surf, fonte_mini, s, BRANCO, (painel.left + 20, yy))

    # piscada vermelha quando erra
    if mg["flash"] > 0:
        FLASH_MG.set_alpha(int(120 * mg["flash"] / 0.3))
        surf.blit(FLASH_MG, CENA.topleft)

    surf.set_clip(clip_ant)

def desenhar_minigame_colmeia(surf, cursor, mg):
    pygame.draw.rect(surf, COR_PAINEL, JANELA_P)
    pygame.draw.rect(surf, COR_BORDA, JANELA_P, width=2)
    desenhar_botao_fechar(surf, FECHAR_P, cursor)

    # cabeçalho: contador (canto superior esquerdo), visitantes, pontos e vidas
    cy_h = FECHAR_P.centery
    surf.blit(icone_relogio_p, icone_relogio_p.get_rect(midleft=(JANELA_P.left + 12, cy_h)))
    seg = max(0, math.ceil(mg["tempo"]))
    r = desenhar_texto(surf, fonte_hud_peq, f"{seg // 60}:{seg % 60:02d}",
                       VERMELHO if seg <= 10 else BRANCO, (JANELA_P.left + 38, cy_h), "midleft")
    r = desenhar_texto(surf, fonte_mini, f"Visitantes {mg['decididos']}/{len(mg['fila'])}",
                       (200, 200, 210), (r.right + 24, cy_h), "midleft")
    desenhar_texto(surf, fonte_mini, f"Pontos {mg['pontos']}", (255, 225, 90), (r.right + 18, cy_h), "midleft")
    passo_c = icone_coracao.get_width() + 4
    hx = FECHAR_P.left - 10 - MG_VIDAS * passo_c
    for i in range(MG_VIDAS):
        ic = icone_coracao if i < mg["vidas"] else icone_coracao_vazio
        surf.blit(ic, ic.get_rect(midleft=(hx + i * passo_c, cy_h)))

    # cena
    desenhar_cena_colmeia(surf, mg)

    # painel de baixo: mensagem e botões
    pygame.draw.rect(surf, (36, 40, 54), PAINEL_MG)
    pygame.draw.line(surf, COR_BORDA, PAINEL_MG.topleft, PAINEL_MG.topright, 2)
    if mg["fase"] in ("jogando", "encerrando"):
        if mg["relogio"] < mg["msg_ate"]:
            desenhar_texto(surf, fonte_peq, mg["msg"], mg["msg_cor"],
                           (JANELA_P.centerx, PAINEL_MG.top + 16), "center")
        else:
            desenhar_texto(surf, fonte_mini, "Compare o código do visitante com a lista de autorizados.",
                           (170, 175, 190), (JANELA_P.centerx, PAINEL_MG.top + 16), "center")
        if mg["fase"] == "jogando":
            desenhar_botao(surf, BOTAO_PERMITIR, "Permitir", cursor, fnt=fonte,
                           cor=(50, 140, 80), cor_hover=(70, 175, 100))
            desenhar_botao(surf, BOTAO_BLOQUEAR, "Bloquear", cursor, fnt=fonte,
                           cor=(170, 60, 60), cor_hover=(210, 80, 80))
        else:
            for b, t in ((BOTAO_PERMITIR, "Permitir"), (BOTAO_BLOQUEAR, "Bloquear")):
                desenhar_botao(surf, b, t, (-1, -1), fnt=fonte, cor=(70, 74, 88))

    # tela de instruções
    if mg["fase"] == "intro":
        surf.blit(ESCURECER_MG, (JANELA_P.left, CENA.top))
        card = pygame.Rect(JANELA_P.left + 40, JANELA_P.top + 46, JANELA_P.width - 80, 216)
        pygame.draw.rect(surf, (45, 50, 64), card)
        pygame.draw.rect(surf, COR_BORDA, card, width=2)
        desenhar_texto(surf, fonte_titulo, "Proteja a colmeia", (255, 225, 90),
                       (card.centerx, card.top + 24), "center")
        textos = ["Os visitantes caminham até a entrada da colmeia. Compare a identificação de cada um com a lista de autorizados.",
                  "Clique em PERMITIR para quem está na lista e em BLOQUEAR para os intrusos.",
                  f"Você tem 1 minuto e {MG_VIDAS} vidas. Cada decisão errada custa 1 vida.",
                  "Fechar (X) = desistir e ficar só com 50% do problema."]
        y = card.top + 48
        passo = fonte_mini.get_linesize() + 3
        for t in textos:
            for linha in quebrar_texto(t, fonte_mini, card.width - 40):
                desenhar_texto(surf, fonte_mini, linha, BRANCO, (card.left + 20, y))
                y += passo
            y += 4
        desenhar_botao(surf, BOTAO_COMECAR, "Começar", cursor)

    # tela de resultado
    elif mg["fase"] == "fim":
        surf.blit(ESCURECER_MG, (JANELA_P.left, CENA.top))
        card = pygame.Rect(0, 0, 380, 200)
        card.midtop = (JANELA_P.centerx, JANELA_P.top + 62)
        venceu = mg["resultado"] == "venceu"
        pygame.draw.rect(surf, (45, 50, 64), card)
        pygame.draw.rect(surf, VERDE if venceu else (235, 120, 120), card, width=3)
        desenhar_texto(surf, fonte_titulo, "Colmeia protegida!" if venceu else "Colmeia em perigo!",
                       VERDE if venceu else VERMELHO, (card.centerx, card.top + 30), "center")
        desenhar_texto(surf, fonte_peq, mg["motivo"], BRANCO, (card.centerx, card.top + 62), "center")
        desenhar_texto(surf, fonte_peq, f"Pontos: {mg['pontos']}", (255, 225, 90),
                       (card.centerx, card.top + 88), "center")
        desenhar_texto(surf, fonte_peq,
                       "Problema 100% concluído!" if venceu else "Problema 50% (só a pergunta)",
                       VERDE if venceu else (200, 200, 210), (card.centerx, card.top + 114), "center")
        desenhar_botao(surf, BOTAO_CONTINUAR, "Continuar", cursor)
# ======================================================================
# fim do minigame da colmeia
# ======================================================================

# ======================================================================
# MINIGAME 2: ENTREGA DE PÓLEN (Validação de dados)
# Pedidos de entrega aparecem em cartões (destino + quantidade de pólen).
# Alguns têm dados errados. O jogador confere cada cartão com as regras e
# clica em APROVAR (a abelha faz a entrega) ou REJEITAR.
# Aprovar um pedido inválido (ou rejeitar um válido) = falha de validação.
# ======================================================================
MP_TEMPO = 60.0            # segundos
MP_VIDAS = 3               # cada falha de validação tira 1 vida
MP_PEDIDOS = 10            # quantos pedidos vêm na partida
MP_INVALIDOS = 4           # quantos deles têm dados incorretos
MP_SLOTS = 4               # quantos cartões ficam na tela ao mesmo tempo
MP_PTS_ACERTO = 10         # pontos que aparecem no minigame (só enfeite)
MP_PTS_ERRO = 5
MP_QTD_MIN, MP_QTD_MAX = 1, 9      # quantidade de pólen aceita
MP_VEL_ABELHA = 320        # pixels por segundo

MP_FLORES = ["Rosa", "Girassol", "Margarida", "Lavanda", "Tulipa"]
MP_FLORES_COR = {          # (pétalas, miolo)
    "Rosa": ((235, 90, 130), (255, 210, 90)),
    "Girassol": ((250, 210, 50), (120, 70, 30)),
    "Margarida": ((250, 250, 255), (250, 200, 50)),
    "Lavanda": ((160, 120, 220), (230, 210, 250)),
    "Tulipa": ((235, 70, 70), (255, 170, 170)),
}
MP_FLORES_FALSAS = ["Orquídea", "Cacto", "Jasmim", "Girasol", "Margarita", "Violeta"]
MP_TIPOS_ERRO = ["destino_vazio", "qtd_vazia", "qtd_alta", "qtd_baixa", "flor_desconhecida"]

# áreas (tudo dentro de JANELA_P)
MP_CARD_W, MP_CARD_H = 132, 122
MP_CARD_Y = JANELA_P.top + 78
MP_REGRAS = pygame.Rect(JANELA_P.left + 16, JANELA_P.top + 38, JANELA_P.width - 32, 36)
MP_ZONA_CARDS = pygame.Rect(JANELA_P.left + 2, MP_CARD_Y - 2, JANELA_P.width - 4, MP_CARD_H + 4)
_mp_cena_y = MP_CARD_Y + MP_CARD_H + 6
MP_CENA = pygame.Rect(JANELA_P.left + 2, _mp_cena_y, JANELA_P.width - 4, JANELA_P.bottom - 2 - _mp_cena_y)
MP_CHAO = MP_CENA.top + 98                              # topo da grama
MP_FLOR_Y = MP_CHAO - 38                                # centro da flor
MP_FLOR_X = [MP_CENA.left + 160 + i * 100 for i in range(len(MP_FLORES))]
MP_ALVO_Y = MP_FLOR_Y - 22                              # onde a abelha paira para entregar
MP_CASA = (MP_CENA.left + 96, MP_CENA.top + 60)         # onde a abelha espera
MP_COLMEIA_X = MP_CENA.left + 44

FLASH_MP = pygame.Surface(MP_CENA.size)
FLASH_MP.fill((255, 40, 40))

def mp_motivo_invalido(destino, qtd):
    """Regras de validação. Devolve o motivo se o pedido é inválido, ou None se está tudo certo."""
    if destino == "":
        return "Destino em branco"
    if qtd is None:
        return "Quantidade em branco"
    if destino not in MP_FLORES:
        return "Flor não cadastrada"
    if not (MP_QTD_MIN <= qtd <= MP_QTD_MAX):
        return "Quantidade fora do limite"
    return None

def mp_novo_pedido(destino, qtd):
    motivo = mp_motivo_invalido(destino, qtd)
    return {"num": 0, "destino": destino, "qtd": qtd, "valido": motivo is None, "motivo": motivo,
            "t": 0.0, "t_saida": 0.0, "decisao": None, "certo": None}

def mp_gerar_pedidos():
    """Sorteia os pedidos da partida (muda a cada vez)."""
    pedidos = []
    for tipo in random.sample(MP_TIPOS_ERRO, MP_INVALIDOS):
        destino = random.choice(MP_FLORES)
        qtd = random.randint(MP_QTD_MIN, MP_QTD_MAX)
        if tipo == "destino_vazio":
            destino = ""
        elif tipo == "qtd_vazia":
            qtd = None
        elif tipo == "qtd_alta":
            qtd = random.choice([10, 12, 15, 20, 50, 99])
        elif tipo == "qtd_baixa":
            qtd = random.choice([0, -1, -3])
        elif tipo == "flor_desconhecida":
            destino = random.choice(MP_FLORES_FALSAS)
        pedidos.append(mp_novo_pedido(destino, qtd))
    for _ in range(MP_PEDIDOS - MP_INVALIDOS):
        pedidos.append(mp_novo_pedido(random.choice(MP_FLORES), random.randint(MP_QTD_MIN, MP_QTD_MAX)))
    random.shuffle(pedidos)
    for i, p in enumerate(pedidos):
        p["num"] = i + 1
    return pedidos

def criar_minigame_polen():
    return {"fase": "intro",          # "intro" | "jogando" | "encerrando" | "fim"
            "tempo": MP_TEMPO, "vidas": MP_VIDAS, "pontos": 0, "decididos": 0,
            "fila": mp_gerar_pedidos(), "proximo": 0,
            "cartoes": [None] * MP_SLOTS, "saindo": [],
            "espera": 0.3, "relogio": 0.0,
            "msg": "", "msg_cor": BRANCO, "msg_ate": 0.0,
            "flash": 0.0, "pausa": 0.0, "resultado": None, "motivo": "",
            "abelha": {"x": float(MP_CASA[0]), "y": float(MP_CASA[1]), "estado": "casa",
                       "alvo": 0, "qtd": 0, "espera": 0.0},
            "entregas": [], "pops": []}

def mp_rect_cartao(slot):
    return pygame.Rect(JANELA_P.left + 16 + slot * (MP_CARD_W + 8), MP_CARD_Y, MP_CARD_W, MP_CARD_H)

def mp_botoes(rect):
    """Botões de aprovar (esquerda) e rejeitar (direita) de um cartão."""
    ok = pygame.Rect(rect.left + 8, rect.bottom - 34, 56, 26)
    no = pygame.Rect(rect.right - 8 - 56, rect.bottom - 34, 56, 26)
    return ok, no

def mp_decidir(mg, slot, aprovar):
    c = mg["cartoes"][slot]
    if c is None or c["t"] < 0.15:             # ainda está aparecendo
        return
    correto = (aprovar == c["valido"])
    c["decisao"], c["certo"], c["t_saida"], c["slot"] = aprovar, correto, 0.0, slot
    mg["cartoes"][slot] = None
    mg["saindo"].append(c)
    mg["decididos"] += 1

    if aprovar and c["valido"]:                # a abelha leva o pólen até a flor
        mg["entregas"].append((MP_FLORES.index(c["destino"]), c["qtd"]))

    if correto:
        mg["pontos"] += MP_PTS_ACERTO
        if aprovar:
            mg["msg"] = f"Entrega aprovada! +{MP_PTS_ACERTO}"
        else:
            mg["msg"] = f"Recusado: {c['motivo'].lower()}! +{MP_PTS_ACERTO}"
        mg["msg_cor"] = VERDE
    else:
        mg["pontos"] = max(0, mg["pontos"] - MP_PTS_ERRO)
        mg["vidas"] -= 1
        if aprovar:
            mg["msg"] = f"Falha de validação: {c['motivo'].lower()}! -1 vida"
        else:
            mg["msg"] = "Errado! O pedido era válido. -1 vida"
        mg["msg_cor"] = VERMELHO
        mg["flash"] = 0.3
    mg["msg_ate"] = mg["relogio"] + 1.8

    if mg["vidas"] <= 0:
        mg["fase"], mg["pausa"] = "encerrando", 0.9
        mg["resultado"], mg["motivo"] = "perdeu", "Falhas de validação demais!"
    elif mg["decididos"] >= len(mg["fila"]):
        mg["fase"], mg["pausa"] = "encerrando", 1.2
        mg["resultado"], mg["motivo"] = "venceu", "Todos os pedidos foram processados!"

def mp_atualizar_abelha(mg, dt):
    b = mg["abelha"]
    if b["estado"] == "casa" and mg["entregas"]:
        b["alvo"], b["qtd"] = mg["entregas"].pop(0)
        b["estado"] = "indo"

    if b["estado"] in ("indo", "voltando"):
        if b["estado"] == "indo":
            tx, ty = MP_FLOR_X[b["alvo"]], MP_ALVO_Y
        else:
            tx, ty = MP_CASA
        dx, dy = tx - b["x"], ty - b["y"]
        dist = math.hypot(dx, dy)
        passo = MP_VEL_ABELHA * dt
        if dist <= passo:
            b["x"], b["y"] = float(tx), float(ty)
            if b["estado"] == "indo":
                b["estado"], b["espera"] = "entregando", 0.35
                mg["pops"].append({"x": tx, "y": ty - 20, "texto": f"+{b['qtd']}", "t": 1.0})
            else:
                b["estado"] = "casa"
        else:
            b["x"] += dx / dist * passo
            b["y"] += dy / dist * passo
    elif b["estado"] == "entregando":
        b["espera"] -= dt
        if b["espera"] <= 0:
            b["estado"] = "voltando"

def atualizar_minigame_polen(mg, dt):
    dt = min(dt, 0.05)
    if mg["fase"] not in ("jogando", "encerrando"):
        return
    mg["relogio"] += dt
    mg["flash"] = max(0.0, mg["flash"] - dt)

    for c in mg["cartoes"]:
        if c is not None:
            c["t"] += dt
    for c in mg["saindo"]:
        c["t_saida"] += dt
    mg["saindo"] = [c for c in mg["saindo"] if c["t_saida"] < 0.3]

    mp_atualizar_abelha(mg, dt)
    for p in mg["pops"]:
        p["t"] -= dt
    mg["pops"] = [p for p in mg["pops"] if p["t"] > 0]

    if mg["fase"] == "encerrando":
        mg["pausa"] -= dt
        if mg["pausa"] <= 0:
            mg["fase"] = "fim"
        return

    # relógio
    mg["tempo"] -= dt
    if mg["tempo"] <= 0:
        mg["tempo"] = 0.0
        mg["fase"] = "fim"
        mg["resultado"], mg["motivo"] = "perdeu", "O tempo acabou!"
        return

    # chegada do próximo pedido (se houver cartão livre)
    if mg["proximo"] < len(mg["fila"]) and None in mg["cartoes"]:
        mg["espera"] -= dt
        if mg["espera"] <= 0:
            slot = mg["cartoes"].index(None)
            c = mg["fila"][mg["proximo"]]
            mg["proximo"] += 1
            c["t"] = 0.0
            mg["cartoes"][slot] = c
            mg["espera"] = 0.4

def clicar_minigame_polen(mg, cursor):
    """Trata o clique. Devolve None (continua) ou os pontos do desafio quando o minigame termina:
    PONTOS_DESAFIO (venceu = 100% do problema) ou PONTOS_DESAFIO // 2 (perdeu/desistiu = 50%)."""
    fase = mg["fase"]
    if fase == "encerrando":
        return None
    if fase == "fim":
        if BOTAO_CONTINUAR.collidepoint(cursor) or FECHAR_P.collidepoint(cursor):
            return PONTOS_DESAFIO if mg["resultado"] == "venceu" else PONTOS_DESAFIO // 2
        return None
    if FECHAR_P.collidepoint(cursor):                 # desistir
        return PONTOS_DESAFIO // 2
    if fase == "intro":
        if BOTAO_COMECAR.collidepoint(cursor):
            mg["fase"] = "jogando"
    elif fase == "jogando":
        for slot, c in enumerate(mg["cartoes"]):
            if c is None:
                continue
            ok, no = mp_botoes(mp_rect_cartao(slot))
            if ok.collidepoint(cursor):
                mp_decidir(mg, slot, True)
                break
            if no.collidepoint(cursor):
                mp_decidir(mg, slot, False)
                break
    return None

# ---------- desenho do minigame da entrega de pólen ----------
def mp_desenhar_botoes(surf, ok, no, cursor):
    for r, base, hover in ((ok, (50, 140, 80), (70, 175, 100)), (no, (170, 60, 60), (210, 80, 80))):
        pygame.draw.rect(surf, hover if r.collidepoint(cursor) else base, r)
        pygame.draw.rect(surf, BRANCO, r, width=2)
    cx, cy = ok.center
    pygame.draw.lines(surf, BRANCO, False, [(cx - 8, cy), (cx - 3, cy + 6), (cx + 8, cy - 6)], 3)
    marca = pygame.Rect(0, 0, 14, 14)
    marca.center = no.center
    desenhar_x(surf, marca, BRANCO, margem=0, largura=3)

def mp_desenhar_cartao(surf, c, rect, cursor, ativo, saindo=False):
    if saindo:
        p = min(1.0, c["t_saida"] / 0.3)
        dy = -int(p * 70)
        fundo, borda = ((40, 110, 60), (90, 200, 110)) if c["certo"] else ((120, 45, 45), (230, 90, 90))
    else:
        p = min(1.0, c["t"] / 0.2)
        dy = -int((1 - p) * 50)
        fundo, borda = (55, 60, 78), (140, 150, 170)
    r = rect.move(0, dy)
    pygame.draw.rect(surf, (20, 22, 30), r.move(3, 3))
    pygame.draw.rect(surf, fundo, r)
    pygame.draw.rect(surf, borda, r, width=2)

    desenhar_texto(surf, fonte_micro, f"Pedido {c['num']}", (255, 225, 90), (r.left + 8, r.top + 5))

    desenhar_texto(surf, fonte_micro, "Destino", (170, 175, 190), (r.left + 8, r.top + 22))
    destino = c["destino"] if c["destino"] else "(em branco)"
    cor_d = BRANCO if c["destino"] else (240, 140, 140)
    fnt_d = fonte_que_cabe(destino, r.width - 16, fonte_mini, fonte_micro)
    desenhar_texto(surf, fnt_d, destino, cor_d, (r.left + 8, r.top + 35))

    desenhar_texto(surf, fonte_micro, "Pólen", (170, 175, 190), (r.left + 8, r.top + 54))
    qtd = f"{c['qtd']} un." if c["qtd"] is not None else "(em branco)"
    cor_q = BRANCO if c["qtd"] is not None else (240, 140, 140)
    fnt_q = fonte_que_cabe(qtd, r.width - 16, fonte_mini, fonte_micro)
    desenhar_texto(surf, fnt_q, qtd, cor_q, (r.left + 8, r.top + 67))

    if ativo and not saindo and c["t"] >= 0.15:
        ok, no = mp_botoes(r)
        mp_desenhar_botoes(surf, ok, no, cursor)

def mp_desenhar_flor(surf, x, nome):
    petala, miolo = MP_FLORES_COR[nome]
    y = MP_FLOR_Y
    pygame.draw.rect(surf, (50, 120, 60), (x - 2, y, 4, MP_CHAO + 4 - y))           # caule
    pygame.draw.rect(surf, (70, 160, 80), (x + 2, y + 20, 10, 4))                   # folhas
    pygame.draw.rect(surf, (70, 160, 80), (x - 12, y + 28, 10, 4))
    for dx, dy in [(-9, 0), (9, 0), (0, -9), (0, 9), (-6, -6), (6, -6), (-6, 6), (6, 6)]:
        pygame.draw.circle(surf, petala, (x + dx, y + dy), 5)
    pygame.draw.circle(surf, miolo, (x, y), 6)
    desenhar_texto(surf, fonte_micro, nome, BRANCO, (x, MP_CHAO + 17), "center", sombra=(40, 90, 40))

def mp_desenhar_cena(surf, mg):
    clip_ant = surf.get_clip()
    surf.set_clip(MP_CENA.clip(clip_ant))

    # céu
    cores_ceu = [(104, 180, 238), (130, 196, 243), (158, 212, 247), (188, 228, 250)]
    alt = (MP_CHAO - MP_CENA.top) // len(cores_ceu) + 1
    for i, cor in enumerate(cores_ceu):
        pygame.draw.rect(surf, cor, (MP_CENA.left, MP_CENA.top + i * alt, MP_CENA.width, alt))
    pygame.draw.rect(surf, (245, 250, 255), (MP_CENA.left + 300, MP_CENA.top + 10, 50, 8))
    pygame.draw.rect(surf, (245, 250, 255), (MP_CENA.left + 308, MP_CENA.top + 5, 30, 7))

    # grama
    pygame.draw.rect(surf, (88, 160, 72), (MP_CENA.left, MP_CHAO, MP_CENA.width, MP_CENA.bottom - MP_CHAO))
    pygame.draw.rect(surf, (120, 190, 90), (MP_CENA.left, MP_CHAO, MP_CENA.width, 3))

    # colmeia (de onde a abelha sai)
    base = MP_CHAO + 6
    for i, w in enumerate([46, 40, 30]):
        r = pygame.Rect(MP_COLMEIA_X - w // 2, base - 22 * (i + 1) + 4, w, 24)
        pygame.draw.ellipse(surf, (240, 185, 50) if i % 2 == 0 else (215, 150, 35), r)
        pygame.draw.ellipse(surf, (150, 95, 10), r, width=2)

    # flores
    for x, nome in zip(MP_FLOR_X, MP_FLORES):
        mp_desenhar_flor(surf, x, nome)

    # abelha
    b = mg["abelha"]
    spr = SPRITES_ESQ["abelha"] if b["estado"] == "voltando" else SPRITES_DIR["abelha"]
    balanco = math.sin(mg["relogio"] * 10) * 3
    bx, by = int(b["x"]), int(b["y"] + balanco)
    surf.blit(spr, spr.get_rect(center=(bx, by)))
    if b["estado"] in ("indo", "entregando"):                  # pólen que ela carrega
        pygame.draw.circle(surf, (255, 210, 60), (bx, by + 16), 8)
        pygame.draw.circle(surf, (170, 120, 20), (bx, by + 16), 8, width=1)
        desenhar_texto(surf, fonte_micro, str(b["qtd"]), (40, 25, 10), (bx, by + 16), "center")

    # "+N" quando entrega
    for p in mg["pops"]:
        yy = p["y"] - int((1 - p["t"]) * 20)
        desenhar_texto(surf, fonte_peq, p["texto"], (255, 225, 90), (p["x"], yy), "center", sombra=SOMBRA)

    # mensagem
    if mg["fase"] in ("jogando", "encerrando") and mg["relogio"] < mg["msg_ate"]:
        fnt_m = fonte_que_cabe(mg["msg"], MP_CENA.width - 40, fonte_peq, fonte_mini, fonte_micro)
        img = fnt_m.render(mg["msg"], False, BRANCO)
        pill = img.get_rect().inflate(18, 8)
        pill.midtop = (MP_CENA.centerx, MP_CENA.top + 4)
        pygame.draw.rect(surf, (25, 28, 36), pill)
        pygame.draw.rect(surf, mg["msg_cor"], pill, width=2)
        surf.blit(img, img.get_rect(center=pill.center))

    # piscada vermelha quando erra
    if mg["flash"] > 0:
        FLASH_MP.set_alpha(int(120 * mg["flash"] / 0.3))
        surf.blit(FLASH_MP, MP_CENA.topleft)

    surf.set_clip(clip_ant)

def desenhar_minigame_polen(surf, cursor, mg):
    pygame.draw.rect(surf, COR_PAINEL, JANELA_P)
    pygame.draw.rect(surf, COR_BORDA, JANELA_P, width=2)
    desenhar_botao_fechar(surf, FECHAR_P, cursor)

    # cabeçalho: contador, pedidos, pontos e vidas
    cy_h = FECHAR_P.centery
    surf.blit(icone_relogio_p, icone_relogio_p.get_rect(midleft=(JANELA_P.left + 12, cy_h)))
    seg = max(0, math.ceil(mg["tempo"]))
    r = desenhar_texto(surf, fonte_hud_peq, f"{seg // 60}:{seg % 60:02d}",
                       VERMELHO if seg <= 10 else BRANCO, (JANELA_P.left + 38, cy_h), "midleft")
    r = desenhar_texto(surf, fonte_mini, f"Pedidos {mg['decididos']}/{len(mg['fila'])}",
                       (200, 200, 210), (r.right + 24, cy_h), "midleft")
    desenhar_texto(surf, fonte_mini, f"Pontos {mg['pontos']}", (255, 225, 90), (r.right + 18, cy_h), "midleft")
    passo_c = icone_coracao.get_width() + 4
    hx = FECHAR_P.left - 10 - MP_VIDAS * passo_c
    for i in range(MP_VIDAS):
        ic = icone_coracao if i < mg["vidas"] else icone_coracao_vazio
        surf.blit(ic, ic.get_rect(midleft=(hx + i * passo_c, cy_h)))

    # regras de validação (sempre visíveis)
    pygame.draw.rect(surf, (36, 40, 54), MP_REGRAS)
    pygame.draw.rect(surf, COR_BORDA, MP_REGRAS, width=2)
    l1 = "Flores cadastradas: " + ", ".join(MP_FLORES)
    l2 = f"Pólen: de {MP_QTD_MIN} a {MP_QTD_MAX} unidades  |  Nenhum campo em branco"
    larg_r = MP_REGRAS.width - 20
    desenhar_texto(surf, fonte_que_cabe(l1, larg_r, fonte_mini, fonte_micro), l1, (255, 225, 90),
                   (MP_REGRAS.left + 10, MP_REGRAS.centery - 8), "midleft")
    desenhar_texto(surf, fonte_que_cabe(l2, larg_r, fonte_mini, fonte_micro), l2, BRANCO,
                   (MP_REGRAS.left + 10, MP_REGRAS.centery + 9), "midleft")

    # cartões dos pedidos
    clip_ant = surf.get_clip()
    surf.set_clip(MP_ZONA_CARDS.clip(clip_ant))
    for slot in range(MP_SLOTS):                          # contorno dos lugares vazios
        pygame.draw.rect(surf, (48, 53, 70), mp_rect_cartao(slot), width=1)
    cursor_cartoes = cursor if mg["fase"] == "jogando" else (-1, -1)
    for slot, c in enumerate(mg["cartoes"]):
        if c is not None:
            mp_desenhar_cartao(surf, c, mp_rect_cartao(slot), cursor_cartoes, True)
    for c in mg["saindo"]:
        mp_desenhar_cartao(surf, c, mp_rect_cartao(c["slot"]), (-1, -1), False, saindo=True)
    surf.set_clip(clip_ant)

    # cena com a abelha e as flores
    mp_desenhar_cena(surf, mg)

    # tela de instruções
    if mg["fase"] == "intro":
        surf.blit(ESCURECER_MG, (JANELA_P.left, CENA.top))
        card = pygame.Rect(JANELA_P.left + 40, JANELA_P.top + 46, JANELA_P.width - 80, 216)
        pygame.draw.rect(surf, (45, 50, 64), card)
        pygame.draw.rect(surf, COR_BORDA, card, width=2)
        desenhar_texto(surf, fonte_titulo, "Entrega de pólen", (255, 225, 90),
                       (card.centerx, card.top + 24), "center")
        textos = ["Você controla a abelha entregadora. Cada cartão é um pedido: confira o destino e a quantidade com as regras do topo da janela.",
                  "Botão VERDE = aprovar (a abelha faz a entrega). Botão VERMELHO = rejeitar pedidos com dados incorretos.",
                  f"Você tem 1 minuto e {MP_VIDAS} vidas. Aprovar um pedido inválido ou rejeitar um válido custa 1 vida.",
                  "Fechar (X) = desistir e ficar só com 50% do problema."]
        y = card.top + 48
        passo = fonte_mini.get_linesize() + 3
        for t in textos:
            for linha in quebrar_texto(t, fonte_mini, card.width - 40):
                desenhar_texto(surf, fonte_mini, linha, BRANCO, (card.left + 20, y))
                y += passo
            y += 4
        desenhar_botao(surf, BOTAO_COMECAR, "Começar", cursor)

    # tela de resultado
    elif mg["fase"] == "fim":
        surf.blit(ESCURECER_MG, (JANELA_P.left, CENA.top))
        card = pygame.Rect(0, 0, 380, 200)
        card.midtop = (JANELA_P.centerx, JANELA_P.top + 62)
        venceu = mg["resultado"] == "venceu"
        pygame.draw.rect(surf, (45, 50, 64), card)
        pygame.draw.rect(surf, VERDE if venceu else (235, 120, 120), card, width=3)
        desenhar_texto(surf, fonte_titulo, "Pedidos validados!" if venceu else "Falha de validação!",
                       VERDE if venceu else VERMELHO, (card.centerx, card.top + 30), "center")
        desenhar_texto(surf, fonte_peq, mg["motivo"], BRANCO, (card.centerx, card.top + 62), "center")
        desenhar_texto(surf, fonte_peq, f"Pontos: {mg['pontos']}", (255, 225, 90),
                       (card.centerx, card.top + 88), "center")
        desenhar_texto(surf, fonte_peq,
                       "Problema 100% concluído!" if venceu else "Problema 50% (só a pergunta)",
                       VERDE if venceu else (200, 200, 210), (card.centerx, card.top + 114), "center")
        desenhar_botao(surf, BOTAO_CONTINUAR, "Continuar", cursor)
# ======================================================================
# fim do minigame da entrega de pólen
# ======================================================================

# ======================================================================
# FERRAMENTAS COMUNS DOS MINIGAMES NOVOS (3, 4 e 5)
# ======================================================================
FLASH_GEN = pygame.Surface((JANELA_P.width, JANELA_P.height - 34))
FLASH_GEN.fill((255, 40, 40))

def mg_novo(tempo=60.0, vidas=3):
    return {"fase": "intro",          # "intro" | "jogando" | "encerrando" | "fim"
            "tempo": tempo, "vidas": vidas, "pontos": 0, "relogio": 0.0,
            "msg": "", "msg_cor": BRANCO, "msg_ate": 0.0, "flash": 0.0, "pausa": 0.0,
            "resultado": None, "motivo": ""}

def mg_msg(mg, texto, cor, dur=1.6):
    mg["msg"], mg["msg_cor"], mg["msg_ate"] = texto, cor, mg["relogio"] + dur

def mg_acerto(mg, texto, pts=10):
    mg["pontos"] += pts
    mg_msg(mg, texto, VERDE)

def mg_encerrar(mg, venceu, motivo, pausa=0.9):
    mg["fase"], mg["pausa"] = "encerrando", pausa
    mg["resultado"], mg["motivo"] = ("venceu" if venceu else "perdeu"), motivo

def mg_erro(mg, texto, motivo_derrota, pts=5):
    """Falha: perde pontos e 1 vida (e o minigame acaba se as vidas chegarem a zero)."""
    mg["pontos"] = max(0, mg["pontos"] - pts)
    mg["vidas"] -= 1
    mg["flash"] = 0.3
    mg_msg(mg, texto, VERMELHO, 2.0)
    if mg["vidas"] <= 0:
        mg_encerrar(mg, False, motivo_derrota)

def mg_passo(mg, dt):
    """Avança o relógio do minigame. Devolve dt se o jogo está rolando, ou None se não deve atualizar."""
    if mg["fase"] not in ("jogando", "encerrando"):
        return None
    dt = min(dt, 0.05)
    mg["relogio"] += dt
    mg["flash"] = max(0.0, mg["flash"] - dt)
    if mg["fase"] == "encerrando":
        mg["pausa"] -= dt
        if mg["pausa"] <= 0:
            mg["fase"] = "fim"
        return None
    mg["tempo"] -= dt
    if mg["tempo"] <= 0:
        mg["tempo"] = 0.0
        mg["fase"] = "fim"
        mg["resultado"], mg["motivo"] = "perdeu", "O tempo acabou!"
        return None
    return dt

def mg_clique_base(mg, cursor):
    """Cliques comuns (começar, continuar, desistir). Devolve (tratado, pontos_finais)."""
    fase = mg["fase"]
    if fase == "encerrando":
        return True, None
    if fase == "fim":
        if BOTAO_CONTINUAR.collidepoint(cursor) or FECHAR_P.collidepoint(cursor):
            return True, (PONTOS_DESAFIO if mg["resultado"] == "venceu" else PONTOS_DESAFIO // 2)
        return True, None
    if FECHAR_P.collidepoint(cursor):                 # desistir
        return True, PONTOS_DESAFIO // 2
    if fase == "intro":
        if BOTAO_COMECAR.collidepoint(cursor):
            mg["fase"] = "jogando"
        return True, None
    return False, None

def mg_desenhar_base(surf, cursor, mg, rotulo, vidas_max):
    pygame.draw.rect(surf, COR_PAINEL, JANELA_P)
    pygame.draw.rect(surf, COR_BORDA, JANELA_P, width=2)
    desenhar_botao_fechar(surf, FECHAR_P, cursor)
    cy_h = FECHAR_P.centery
    surf.blit(icone_relogio_p, icone_relogio_p.get_rect(midleft=(JANELA_P.left + 12, cy_h)))
    seg = max(0, math.ceil(mg["tempo"]))
    r = desenhar_texto(surf, fonte_hud_peq, f"{seg // 60}:{seg % 60:02d}",
                       VERMELHO if seg <= 10 else BRANCO, (JANELA_P.left + 38, cy_h), "midleft")
    r = desenhar_texto(surf, fonte_mini, rotulo, (200, 200, 210), (r.right + 24, cy_h), "midleft")
    desenhar_texto(surf, fonte_mini, f"Pontos {mg['pontos']}", (255, 225, 90), (r.right + 18, cy_h), "midleft")
    passo_c = icone_coracao.get_width() + 4
    hx = FECHAR_P.left - 10 - vidas_max * passo_c
    for i in range(vidas_max):
        ic = icone_coracao if i < mg["vidas"] else icone_coracao_vazio
        surf.blit(ic, ic.get_rect(midleft=(hx + i * passo_c, cy_h)))

def mg_desenhar_msg(surf, mg, y):
    """Mostra a mensagem atual (se houver). Devolve True se desenhou."""
    if mg["fase"] in ("jogando", "encerrando") and mg["relogio"] < mg["msg_ate"]:
        fnt = fonte_que_cabe(mg["msg"], JANELA_P.width - 40, fonte_peq, fonte_mini, fonte_micro)
        img = fnt.render(mg["msg"], False, BRANCO)
        pill = img.get_rect().inflate(18, 8)
        pill.midtop = (JANELA_P.centerx, y)
        pygame.draw.rect(surf, (25, 28, 36), pill)
        pygame.draw.rect(surf, mg["msg_cor"], pill, width=2)
        surf.blit(img, img.get_rect(center=pill.center))
        return True
    return False

def mg_desenhar_flash(surf, mg):
    if mg["flash"] > 0:
        FLASH_GEN.set_alpha(int(110 * mg["flash"] / 0.3))
        surf.blit(FLASH_GEN, (JANELA_P.left, JANELA_P.top + 34))

def mg_desenhar_intro(surf, cursor, titulo, textos):
    surf.blit(ESCURECER_MG, (JANELA_P.left, CENA.top))
    card = pygame.Rect(JANELA_P.left + 40, JANELA_P.top + 46, JANELA_P.width - 80, 216)
    pygame.draw.rect(surf, (45, 50, 64), card)
    pygame.draw.rect(surf, COR_BORDA, card, width=2)
    desenhar_texto(surf, fonte_titulo, titulo, (255, 225, 90), (card.centerx, card.top + 24), "center")
    y = card.top + 48
    passo = fonte_mini.get_linesize() + 3
    for t in textos:
        for linha in quebrar_texto(t, fonte_mini, card.width - 40):
            desenhar_texto(surf, fonte_mini, linha, BRANCO, (card.left + 20, y))
            y += passo
        y += 6
    desenhar_botao(surf, BOTAO_COMECAR, "Começar", cursor)

def mg_desenhar_fim(surf, cursor, mg, titulo_venceu, titulo_perdeu):
    surf.blit(ESCURECER_MG, (JANELA_P.left, CENA.top))
    card = pygame.Rect(0, 0, 380, 200)
    card.midtop = (JANELA_P.centerx, JANELA_P.top + 62)
    venceu = mg["resultado"] == "venceu"
    pygame.draw.rect(surf, (45, 50, 64), card)
    pygame.draw.rect(surf, VERDE if venceu else (235, 120, 120), card, width=3)
    desenhar_texto(surf, fonte_titulo, titulo_venceu if venceu else titulo_perdeu,
                   VERDE if venceu else VERMELHO, (card.centerx, card.top + 30), "center")
    desenhar_texto(surf, fonte_peq, mg["motivo"], BRANCO, (card.centerx, card.top + 62), "center")
    desenhar_texto(surf, fonte_peq, f"Pontos: {mg['pontos']}", (255, 225, 90),
                   (card.centerx, card.top + 88), "center")
    desenhar_texto(surf, fonte_peq,
                   "Problema 100% concluído!" if venceu else "Problema 50% (só a pergunta)",
                   VERDE if venceu else (200, 200, 210), (card.centerx, card.top + 114), "center")
    desenhar_botao(surf, BOTAO_CONTINUAR, "Continuar", cursor)

def desenhar_tracejado(surf, cor, p1, p2, largura=2, traco=8, vazio=6):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    dist = math.hypot(dx, dy)
    if dist == 0:
        return
    ux, uy = dx / dist, dy / dist
    d = 0.0
    while d < dist:
        e = min(d + traco, dist)
        pygame.draw.line(surf, cor, (p1[0] + ux * d, p1[1] + uy * d), (p1[0] + ux * e, p1[1] + uy * e), largura)
        d += traco + vazio

# ======================================================================
# MINIGAME 3: ORGANIZANDO A COLMEIA (Cache e otimização)
# As abelhas buscam os mesmos recursos toda hora. O jogador arrasta cada
# recurso para o depósito certo: os mais pedidos vão para o RÁPIDO (cache).
# ======================================================================
MC_VIDAS = 3
MC_PTS = 10
MC_RECURSOS = ["Néctar", "Pólen", "Mel", "Cera", "Água", "Própolis", "Geleia", "Resina", "Larvas", "Ervas"]
MC_COR = {"Néctar": (240, 190, 60), "Pólen": (250, 230, 90), "Mel": (235, 150, 40), "Cera": (230, 215, 170),
          "Água": (100, 170, 235), "Própolis": (160, 100, 50), "Geleia": (245, 200, 220),
          "Resina": (190, 130, 60), "Larvas": (235, 235, 225), "Ervas": (90, 190, 100)}
# (nome, vagas, distância percorrida pelas abelhas)
MC_DEPOSITOS = [("Rápido (cache)", 3, 1), ("Geral", 4, 3), ("Distante", 3, 6)]
MC_COR_DEP = [(255, 215, 90), (120, 180, 240), (170, 175, 190)]
MC_DEP_W, MC_DEP_H = 184, 130
MC_DEP_Y = JANELA_P.top + 42

def mc_rect_dep(t):
    return pygame.Rect(JANELA_P.left + 8 + t * (MC_DEP_W + 8), MC_DEP_Y, MC_DEP_W, MC_DEP_H)

def mc_rect_slot(t, s):
    dep = mc_rect_dep(t)
    return pygame.Rect(dep.left + 8, dep.top + 38 + s * 23, dep.width - 16, 21)

def mc_rect_pilha(i):
    col, lin = i % 5, i // 5
    return pygame.Rect(JANELA_P.left + 8 + col * 115, JANELA_P.top + 228 + lin * 46, 108, 40)

def mc_gerar_itens():
    altas = sorted(random.sample(range(55, 100), 3), reverse=True)
    medias = sorted(random.sample(range(22, 50), 4), reverse=True)
    baixas = sorted(random.sample(range(2, 16), 3), reverse=True)
    freqs = altas + medias + baixas
    nomes = MC_RECURSOS[:]
    random.shuffle(nomes)
    itens = []
    for i, (nome, f) in enumerate(zip(nomes, freqs)):
        tier = 0 if i < 3 else (1 if i < 7 else 2)
        itens.append({"nome": nome, "freq": f, "tier": tier, "lugar": None, "pilha": 0})
    random.shuffle(itens)
    for i, it in enumerate(itens):
        it["pilha"] = i
    return itens

def mc_custo(itens):
    """Deslocamentos por minuto: pedidos x distância do depósito (recurso sem depósito = distante)."""
    total = 0
    for it in itens:
        t = it["lugar"][0] if it["lugar"] else 2
        total += it["freq"] * MC_DEPOSITOS[t][2]
    return total

def criar_minigame_cache():
    mg = mg_novo()
    mg["itens"] = mc_gerar_itens()
    mg["arrasto"] = None
    mg["custo_ini"] = mc_custo(mg["itens"])
    mg["custo_meta"] = sum(it["freq"] * MC_DEPOSITOS[it["tier"]][2] for it in mg["itens"])
    return mg

def atualizar_minigame_cache(mg, dt):
    mg_passo(mg, dt)

def clicar_minigame_cache(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    for it in mg["itens"]:
        if it["lugar"] is None:
            r = mc_rect_pilha(it["pilha"])
            if r.collidepoint(cursor):
                mg["arrasto"] = {"item": it, "ox": cursor[0] - r.x, "oy": cursor[1] - r.y}
                break
    return None

def soltar_minigame_cache(mg, cursor):
    a = mg["arrasto"]
    mg["arrasto"] = None
    if a is None or mg["fase"] != "jogando":
        return None
    it = a["item"]
    for t in range(len(MC_DEPOSITOS)):
        if mc_rect_dep(t).collidepoint(cursor):
            if t == it["tier"]:
                slot = sum(1 for x in mg["itens"] if x["lugar"] and x["lugar"][0] == t)
                it["lugar"] = (t, slot)
                mg_acerto(mg, f"{it['nome']} no depósito certo! +{MC_PTS}", MC_PTS)
                if all(x["lugar"] for x in mg["itens"]):
                    mg_encerrar(mg, True, "Todos os recursos foram organizados!")
            elif t < it["tier"]:
                mg_erro(mg, f"{it['nome']} é pouco pedido para um depósito tão rápido! -1 vida",
                        "A colmeia continua congestionada!")
            else:
                mg_erro(mg, f"{it['nome']} é muito pedido para ficar tão longe! -1 vida",
                        "A colmeia continua congestionada!")
            break
    return None

def mc_desenhar_chip(surf, it, rect, compacto, cor_fundo=(70, 76, 98), borda=(140, 150, 170)):
    pygame.draw.rect(surf, cor_fundo, rect)
    pygame.draw.rect(surf, borda, rect, width=2)
    pygame.draw.rect(surf, MC_COR[it["nome"]], (rect.left + 6, rect.centery - 5, 10, 10))
    if compacto:
        desenhar_texto(surf, fonte_mini, it["nome"], BRANCO, (rect.left + 24, rect.centery), "midleft")
        desenhar_texto(surf, fonte_micro, f"{it['freq']}", (255, 225, 90), (rect.right - 8, rect.centery), "midright")
    else:
        txt = f"{it['freq']} pedidos"
        desenhar_texto(surf, fonte_que_cabe(it["nome"], rect.width - 28, fonte_mini, fonte_micro),
                       it["nome"], BRANCO, (rect.left + 24, rect.top + 7))
        desenhar_texto(surf, fonte_que_cabe(txt, rect.width - 28, fonte_micro), txt, (255, 225, 90),
                       (rect.left + 24, rect.top + 23))

def desenhar_minigame_cache(surf, cursor, mg):
    n_ok = sum(1 for it in mg["itens"] if it["lugar"])
    mg_desenhar_base(surf, cursor, mg, f"Organizados {n_ok}/{len(mg['itens'])}", MC_VIDAS)
    jogando = mg["fase"] == "jogando"
    arr = mg["arrasto"] if jogando else None
    T = JANELA_P.top

    # depósitos
    for t, (nome, cap, dist) in enumerate(MC_DEPOSITOS):
        r = mc_rect_dep(t)
        hover = arr is not None and r.collidepoint(cursor)
        pygame.draw.rect(surf, (58, 78, 108) if hover else (36, 40, 54), r)
        pygame.draw.rect(surf, MC_COR_DEP[t], r, width=3 if hover else 2)
        desenhar_texto(surf, fonte_que_cabe(nome, r.width - 20, fonte_mini, fonte_micro), nome,
                       MC_COR_DEP[t], (r.left + 10, r.top + 6))
        desenhar_texto(surf, fonte_micro, f"distância: {dist}", (170, 175, 190), (r.left + 10, r.top + 22))
        for s in range(cap):
            pygame.draw.rect(surf, (52, 57, 76), mc_rect_slot(t, s), width=1)
    for it in mg["itens"]:
        if it["lugar"]:
            mc_desenhar_chip(surf, it, mc_rect_slot(*it["lugar"]), True, (40, 100, 60), (90, 200, 110))

    # deslocamentos (quanto menor, melhor)
    custo = mc_custo(mg["itens"])
    desenhar_texto(surf, fonte_mini, f"Deslocamentos por minuto: {custo}", BRANCO,
                   (JANELA_P.left + 8, T + 183), "midleft")
    desenhar_texto(surf, fonte_mini, f"Meta: {mg['custo_meta']}", (255, 225, 90),
                   (JANELA_P.right - 8, T + 183), "midright")
    barra = pygame.Rect(JANELA_P.left + 8, T + 191, JANELA_P.width - 16, 7)
    pygame.draw.rect(surf, (20, 22, 30), barra)
    frac = custo / mg["custo_ini"] if mg["custo_ini"] else 0
    cor_b = (90, 200, 110) if custo <= mg["custo_meta"] else (230, 160, 50)
    pygame.draw.rect(surf, cor_b, (barra.left, barra.top, int(barra.width * frac), barra.height))
    mx = barra.left + int(barra.width * mg["custo_meta"] / mg["custo_ini"])
    pygame.draw.line(surf, (255, 225, 90), (mx, barra.top - 3), (mx, barra.bottom + 2), 2)

    # mensagem ou dica
    if not mg_desenhar_msg(surf, mg, T + 203):
        desenhar_texto(surf, fonte_micro, "Arraste cada recurso para o depósito certo (o número é de pedidos por minuto).",
                       (170, 175, 190), (JANELA_P.centerx, T + 212), "center")

    # pilha de recursos
    for i in range(len(mg["itens"])):
        pygame.draw.rect(surf, (48, 53, 70), mc_rect_pilha(i), width=1)
    for it in mg["itens"]:
        if it["lugar"] is None and not (arr and arr["item"] is it):
            r = mc_rect_pilha(it["pilha"])
            quente = jogando and arr is None and r.collidepoint(cursor)
            mc_desenhar_chip(surf, it, r, False, COR_HOVER if quente else (70, 76, 98))

    # recurso sendo arrastado
    if arr:
        r = pygame.Rect(cursor[0] - arr["ox"], cursor[1] - arr["oy"], 108, 40)
        pygame.draw.rect(surf, (20, 22, 30), r.move(4, 4))
        mc_desenhar_chip(surf, arr["item"], r, False, (95, 110, 150), BRANCO)

    mg_desenhar_flash(surf, mg)
    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Organizando a colmeia", [
            "Os mesmos recursos estão sendo buscados toda hora e a colmeia congestionou. Cada recurso mostra seus pedidos por minuto.",
            "Arraste os mais pedidos para o depósito RÁPIDO (cache), os médios para o GERAL e os raros para o DISTANTE.",
            f"1 minuto e {MC_VIDAS} vidas. Depósito errado = -1 vida. Fechar (X) = desistir (50%)."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Colmeia otimizada!", "Colmeia congestionada!")

# ======================================================================
# MINIGAME 4: REPARE A COLMEIA (Testes de regressão)
# Duas grades de favos: a versão estável e a atualizada. O jogador clica
# nas células da versão atualizada que ficaram diferentes da referência.
# ======================================================================
MR_VIDAS = 3
MR_PTS = 10
MR_RAIO = 24
MR_LARG = math.sqrt(3) * MR_RAIO
MR_COLS, MR_LINHAS = 6, 5
MR_DEFEITOS = 6
MR_CORES = [(245, 190, 55), (236, 128, 48), (252, 234, 160), (190, 215, 110)]
MR_SIMBOLOS = ["ponto", "losango", "cruz", "triangulo"]
MR_COR_SIMBOLO = (60, 35, 10)
MR_GRADE_X = [JANELA_P.left + 12, JANELA_P.left + 12 + 270 + 20]
MR_GRADE_Y = JANELA_P.top + 62

def mr_centro(g, idx):
    col, lin = idx % MR_COLS, idx // MR_COLS
    x = MR_GRADE_X[g] + MR_LARG / 2 + col * MR_LARG + (MR_LARG / 2 if lin % 2 else 0)
    y = MR_GRADE_Y + MR_RAIO + lin * 1.5 * MR_RAIO
    return x, y

def mr_hex(cx, cy, raio, ang0=30):
    return [(cx + raio * math.cos(math.radians(ang0 + 60 * k)),
             cy + raio * math.sin(math.radians(ang0 + 60 * k))) for k in range(6)]

def mr_gerar():
    """Cria a grade correta, uma cópia com defeitos e a lista de células com defeito."""
    ref = []
    for _ in range(MR_COLS * MR_LINHAS):
        simb = random.choice(MR_SIMBOLOS) if random.random() < 0.85 else None
        ref.append({"cor": random.randrange(len(MR_CORES)), "simbolo": simb, "forma": "normal", "desl": (0, 0)})
    idxs = random.sample(range(len(ref)), MR_DEFEITOS)
    tipos = ["cor", "simbolo", "posicao", "forma"]
    tipos = (tipos + [random.choice(tipos) for _ in range(MR_DEFEITOS)])[:MR_DEFEITOS]
    random.shuffle(tipos)
    for i, tipo in zip(idxs, tipos):             # posição precisa de um símbolo para deslocar
        if tipo == "posicao" and ref[i]["simbolo"] is None:
            ref[i]["simbolo"] = random.choice(MR_SIMBOLOS)
    novo = [dict(c) for c in ref]
    for i, tipo in zip(idxs, tipos):
        if tipo == "cor":
            novo[i]["cor"] = (ref[i]["cor"] + random.randint(1, len(MR_CORES) - 1)) % len(MR_CORES)
        elif tipo == "simbolo":
            opcoes = [s for s in MR_SIMBOLOS + [None] if s != ref[i]["simbolo"]]
            novo[i]["simbolo"] = random.choice(opcoes)
        elif tipo == "posicao":
            novo[i]["desl"] = random.choice([(8, -6), (-8, 6), (8, 6), (-8, -6)])
        else:
            novo[i]["forma"] = random.choice(["pequena", "girada"])
    return ref, novo, set(idxs)

def criar_minigame_regressao():
    mg = mg_novo()
    mg["ref"], mg["novo"], mg["defeitos"] = mr_gerar()
    mg["corrigidas"] = set()
    mg["erros_cel"] = {}
    return mg

def atualizar_minigame_regressao(mg, dt):
    mg_passo(mg, dt)

def clicar_minigame_regressao(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    # acha a célula mais perto do clique (vale clicar em qualquer uma das duas grades)
    melhor, dist_melhor = None, 1e9
    for g in (0, 1):
        for idx in range(MR_COLS * MR_LINHAS):
            cx, cy = mr_centro(g, idx)
            d = math.hypot(cursor[0] - cx, cursor[1] - cy)
            if d < dist_melhor:
                melhor, dist_melhor = idx, d
    if melhor is None or dist_melhor > MR_RAIO:
        return None
    if melhor in mg["corrigidas"]:
        return None
    if melhor in mg["defeitos"]:
        mg["corrigidas"].add(melhor)
        mg_acerto(mg, f"Defeito corrigido! +{MR_PTS}", MR_PTS)
        if len(mg["corrigidas"]) >= len(mg["defeitos"]):
            mg_encerrar(mg, True, "Todos os defeitos foram corrigidos!")
    else:
        mg["erros_cel"][melhor] = mg["relogio"] + 0.8
        mg_erro(mg, "Essa célula está igual à referência! -1 vida", "Alarmes falsos demais!")
    return None

def mr_desenhar_simbolo(surf, simbolo, sx, sy):
    c = MR_COR_SIMBOLO
    if simbolo == "ponto":
        pygame.draw.circle(surf, c, (sx, sy), 5)
    elif simbolo == "losango":
        pygame.draw.polygon(surf, c, [(sx, sy - 8), (sx + 7, sy), (sx, sy + 8), (sx - 7, sy)])
    elif simbolo == "cruz":
        pygame.draw.rect(surf, c, (sx - 2, sy - 7, 4, 14))
        pygame.draw.rect(surf, c, (sx - 7, sy - 2, 14, 4))
    elif simbolo == "triangulo":
        pygame.draw.polygon(surf, c, [(sx, sy - 8), (sx + 8, sy + 6), (sx - 8, sy + 6)])

def mr_desenhar_celula(surf, cel, cx, cy):
    raio, ang0 = MR_RAIO - 2, 30
    if cel["forma"] == "pequena":
        raio *= 0.62
    elif cel["forma"] == "girada":
        ang0 = 0
    pts = mr_hex(cx, cy, raio, ang0)
    pygame.draw.polygon(surf, MR_CORES[cel["cor"]], pts)
    pygame.draw.polygon(surf, (150, 95, 10), pts, 2)
    if cel["simbolo"]:
        mr_desenhar_simbolo(surf, cel["simbolo"], int(cx + cel["desl"][0]), int(cy + cel["desl"][1]))

def desenhar_minigame_regressao(surf, cursor, mg):
    mg_desenhar_base(surf, cursor, mg, f"Defeitos {len(mg['corrigidas'])}/{len(mg['defeitos'])}", MR_VIDAS)
    T = JANELA_P.top

    titulos = ["Versão estável (referência)", "Versão atualizada"]
    for g in (0, 1):
        cx = MR_GRADE_X[g] + 135
        desenhar_texto(surf, fonte_que_cabe(titulos[g], 266, fonte_mini, fonte_micro), titulos[g],
                       (255, 225, 90) if g == 0 else BRANCO, (cx, T + 48), "center")
    pygame.draw.line(surf, COR_BORDA, (JANELA_P.centerx, T + 40), (JANELA_P.centerx, T + 262), 1)

    for idx in range(MR_COLS * MR_LINHAS):
        cx0, cy0 = mr_centro(0, idx)
        mr_desenhar_celula(surf, mg["ref"][idx], cx0, cy0)
        cx1, cy1 = mr_centro(1, idx)
        if idx in mg["corrigidas"]:
            mr_desenhar_celula(surf, mg["ref"][idx], cx1, cy1)           # reparada: volta a ficar igual
            pygame.draw.polygon(surf, VERDE, mr_hex(cx1, cy1, MR_RAIO - 1), 3)
        else:
            mr_desenhar_celula(surf, mg["novo"][idx], cx1, cy1)
        if mg["erros_cel"].get(idx, 0) > mg["relogio"]:                  # clique errado
            for (px, py) in ((cx0, cy0), (cx1, cy1)):
                pygame.draw.polygon(surf, VERMELHO, mr_hex(px, py, MR_RAIO - 1), 3)

    # destaque da célula sob o mouse
    if mg["fase"] == "jogando":
        for g in (0, 1):
            for idx in range(MR_COLS * MR_LINHAS):
                cx, cy = mr_centro(g, idx)
                if math.hypot(cursor[0] - cx, cursor[1] - cy) <= MR_LARG / 2:
                    pygame.draw.polygon(surf, BRANCO, mr_hex(cx, cy, MR_RAIO - 1), 2)

    if not mg_desenhar_msg(surf, mg, T + 268):
        y = T + 272
        for linha in quebrar_texto("Clique nas células que ficaram diferentes da referência: cor, formato, símbolo ou posição.",
                                   fonte_mini, JANELA_P.width - 40):
            desenhar_texto(surf, fonte_mini, linha, (170, 175, 190), (JANELA_P.centerx, y), "midtop")
            y += fonte_mini.get_linesize() + 2

    mg_desenhar_flash(surf, mg)
    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Repare a colmeia", [
            "Depois de uma atualização, a colmeia passou a apresentar defeitos. À esquerda está a versão correta; à direita, a atualizada.",
            "Clique nas células que estão diferentes da referência: cor, formato, símbolo ou posição.",
            f"1 minuto e {MR_VIDAS} vidas. Célula normal = -1 vida. Fechar (X) = desistir (50%)."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Colmeia reparada!", "Colmeia com defeitos!")

# ======================================================================
# MINIGAME 5: CONECTANDO A COLMEIA (APIs)
# Os setores perderam a comunicação. O jogador arrasta linhas entre os setores
# (só pelas rotas disponíveis) para que cada mensagem chegue ao destino.
# ======================================================================
MA_VIDAS = 3
MA_NOMES = ["Portaria", "Armazém", "Berçário", "Central", "Rainha", "Pesquisa", "Mercado"]
MA_POS = [(46, 120), (170, 40), (170, 200), (300, 120), (430, 40), (430, 200), (530, 120)]
MA_ROTAS_OK = [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (3, 5), (4, 6), (5, 6)]
MA_ROTAS_QUEBRADAS = [(0, 3), (4, 5), (1, 4)]
MA_MENSAGENS = [[(0, 4), (2, 6), (1, 5)],
                [(0, 6), (1, 2), (4, 5)],
                [(1, 6), (2, 4), (0, 5)]]
MA_COR_MSG = [(240, 120, 120), (120, 200, 240), (150, 230, 130)]
MA_GX, MA_GY = JANELA_P.left + 8, JANELA_P.top + 44
MA_NO_R = 15

def ma_pos(i):
    return MA_GX + MA_POS[i][0], MA_GY + MA_POS[i][1]

def ma_no_em(cursor, folga=8):
    for i in range(len(MA_NOMES)):
        px, py = ma_pos(i)
        if math.hypot(cursor[0] - px, cursor[1] - py) <= MA_NO_R + folga:
            return i
    return None

def ma_caminho(links, a, b):
    """Procura um caminho de a até b usando só as conexões já feitas. Devolve a lista de setores ou None."""
    anterior, fila = {a: None}, [a]
    while fila:
        n = fila.pop(0)
        if n == b:
            break
        for (x, y) in links:
            for u, v in ((x, y), (y, x)):
                if u == n and v not in anterior:
                    anterior[v] = n
                    fila.append(v)
    if b not in anterior:
        return None
    caminho, n = [], b
    while n is not None:
        caminho.append(n)
        n = anterior[n]
    return caminho[::-1]

def criar_minigame_api():
    mg = mg_novo()
    mg["mensagens"] = random.choice(MA_MENSAGENS)
    mg["links"] = set()
    mg["entregues"] = set()
    mg["pulsos"] = []
    mg["arrasto"] = None
    return mg

def atualizar_minigame_api(mg, dt):
    if mg["fase"] in ("jogando", "encerrando"):
        for p in mg["pulsos"]:
            p["d"] += 300 * min(dt, 0.05)
        mg["pulsos"] = [p for p in mg["pulsos"] if p["d"] < p["comp"] + 10]
    mg_passo(mg, dt)

def ma_conectar(mg, a, b):
    par = (min(a, b), max(a, b))
    nomes = f"{MA_NOMES[a]} e {MA_NOMES[b]}"
    if par in mg["links"]:
        mg_msg(mg, "Essa conexão já existe.", (200, 200, 210), 1.2)
    elif par in MA_ROTAS_OK:
        mg["links"].add(par)
        novas = []
        for k, (o, d) in enumerate(mg["mensagens"]):
            if k not in mg["entregues"]:
                caminho = ma_caminho(mg["links"], o, d)
                if caminho:
                    mg["entregues"].add(k)
                    novas.append(k)
                    pontos = [ma_pos(i) for i in caminho]
                    comp = sum(math.hypot(pontos[j + 1][0] - pontos[j][0], pontos[j + 1][1] - pontos[j][1])
                               for j in range(len(pontos) - 1))
                    mg["pulsos"].append({"pontos": pontos, "comp": comp, "d": 0.0, "cor": MA_COR_MSG[k]})
        if novas:
            mg_acerto(mg, "Mensagem entregue! +10", 10 * len(novas))
        else:
            mg_msg(mg, f"{nomes} conectados!", VERDE, 1.4)
        if len(mg["entregues"]) >= len(mg["mensagens"]):
            mg_encerrar(mg, True, "A comunicação foi restabelecida!", 1.4)
    elif par in MA_ROTAS_QUEBRADAS:
        mg_erro(mg, "Rota instável! A mensagem se perdeu. -1 vida", "As conexões falharam!")
    else:
        mg_erro(mg, "Não existe rota entre esses setores! -1 vida", "As conexões falharam!")

def clicar_minigame_api(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    i = ma_no_em(cursor)
    if i is not None:
        mg["arrasto"] = {"origem": i}
    return None

def soltar_minigame_api(mg, cursor):
    a = mg["arrasto"]
    mg["arrasto"] = None
    if a is None or mg["fase"] != "jogando":
        return None
    destino = ma_no_em(cursor, 12)
    if destino is not None and destino != a["origem"]:
        ma_conectar(mg, a["origem"], destino)
    return None

def desenhar_minigame_api(surf, cursor, mg):
    mg_desenhar_base(surf, cursor, mg, f"Mensagens {len(mg['entregues'])}/{len(mg['mensagens'])}", MA_VIDAS)
    T = JANELA_P.top
    jogando = mg["fase"] == "jogando"
    arr = mg["arrasto"] if jogando else None

    # dica ou mensagem
    if not mg_desenhar_msg(surf, mg, T + 38):
        desenhar_texto(surf, fonte_micro, "Arraste de um setor a outro pelas rotas tracejadas. Rotas vermelhas estão instáveis.",
                       (170, 175, 190), (JANELA_P.centerx, T + 48), "center")

    # rotas disponíveis e instáveis
    for (a, b) in MA_ROTAS_OK:
        desenhar_tracejado(surf, (95, 105, 130), ma_pos(a), ma_pos(b))
    for (a, b) in MA_ROTAS_QUEBRADAS:
        pa, pb = ma_pos(a), ma_pos(b)
        desenhar_tracejado(surf, (170, 70, 70), pa, pb)
        mx, my = (pa[0] + pb[0]) // 2, (pa[1] + pb[1]) // 2
        pygame.draw.circle(surf, (40, 24, 28), (mx, my), 9)
        desenhar_x(surf, pygame.Rect(mx - 9, my - 9, 18, 18), (235, 90, 90), margem=5, largura=2)

    # conexões feitas
    for (a, b) in mg["links"]:
        pygame.draw.line(surf, (255, 215, 90), ma_pos(a), ma_pos(b), 6)
        pygame.draw.line(surf, (255, 245, 170), ma_pos(a), ma_pos(b), 2)

    # linha que está sendo arrastada
    if arr:
        pygame.draw.line(surf, BRANCO, ma_pos(arr["origem"]), cursor, 3)

    # mensagens viajando
    for p in mg["pulsos"]:
        resto = min(p["d"], p["comp"])
        for j in range(len(p["pontos"]) - 1):
            (x0, y0), (x1, y1) = p["pontos"][j], p["pontos"][j + 1]
            seg = math.hypot(x1 - x0, y1 - y0)
            if resto <= seg:
                f = resto / seg if seg else 0
                px, py = int(x0 + (x1 - x0) * f), int(y0 + (y1 - y0) * f)
                pygame.draw.circle(surf, p["cor"], (px, py), 8)
                pygame.draw.circle(surf, BRANCO, (px, py), 8, 2)
                break
            resto -= seg

    # setores
    alvo = ma_no_em(cursor, 12) if arr else None
    for i, nome in enumerate(MA_NOMES):
        px, py = ma_pos(i)
        for k, (o, d) in enumerate(mg["mensagens"]):          # anel colorido: origem/destino de uma mensagem
            if i in (o, d):
                pygame.draw.circle(surf, MA_COR_MSG[k], (px, py), MA_NO_R + 6, 3)
        cor_no = (240, 190, 60) if nome == "Central" else (60, 100, 180)
        pygame.draw.circle(surf, cor_no, (px, py), MA_NO_R)
        pygame.draw.circle(surf, BRANCO if i == alvo else (210, 215, 225), (px, py), MA_NO_R, 3 if i == alvo else 2)
        desenhar_texto(surf, fonte_micro, nome, BRANCO, (px, py + MA_NO_R + 14), "center", sombra=SOMBRA)

    # lista de mensagens
    for k, (o, d) in enumerate(mg["mensagens"]):
        r = pygame.Rect(JANELA_P.left + 8 + k * 192, T + 296, 184, 30)
        feita = k in mg["entregues"]
        pygame.draw.rect(surf, (40, 100, 60) if feita else (36, 40, 54), r)
        pygame.draw.rect(surf, MA_COR_MSG[k], r, width=2)
        txt = f"{MA_NOMES[o]} -> {MA_NOMES[d]}"
        desenhar_texto(surf, fonte_que_cabe(txt, r.width - 40, fonte_mini, fonte_micro), txt, BRANCO,
                       (r.left + 10, r.centery), "midleft")
        if feita:
            desenhar_check(surf, pygame.Rect(r.right - 28, r.centery - 11, 22, 22))

    mg_desenhar_flash(surf, mg)
    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Conectando a colmeia", [
            "Os setores da colmeia perderam a comunicação. Cada mensagem da lista de baixo precisa ir de um setor a outro.",
            "Arraste de um setor até outro para criar uma conexão, usando só as rotas tracejadas. As vermelhas estão instáveis.",
            f"1 minuto e {MA_VIDAS} vidas. Rota inválida = -1 vida. Fechar (X) = desistir (50%)."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Comunicação restabelecida!", "Setores incomunicáveis!")
# ======================================================================
# fim dos minigames 3, 4 e 5
# ======================================================================

# ======================================================================
# MINIGAME 6: FLUXO DE ABELHAS (Controle de concorrência)
# Três abelhas precisam modificar recursos compartilhados da colmeia.
# Cada cartão é uma tarefa: abelha + número da tarefa + recurso usado.
# O jogador monta a linha do tempo arrastando os cartões. Cartões na mesma
# coluna rodam AO MESMO TEMPO, então:
#   - duas abelhas não podem mexer no mesmo recurso na mesma coluna;
#   - cada abelha faz as suas tarefas na ordem (1, 2, 3).
# Depois o jogador clica em EXECUTAR e as colunas rodam uma a uma.
# ======================================================================
MF_VIDAS = 3
MF_PTS = 10                 # pontos por coluna executada sem conflito (só enfeite)
MF_ABELHAS = [("A", (250, 200, 50)), ("B", (110, 180, 240)), ("C", (240, 130, 190))]
MF_RECURSOS = ["Mel", "Pólen", "Cera", "Néctar"]
MF_COR_REC = {"Mel": (235, 150, 40), "Pólen": (250, 230, 90), "Cera": (230, 215, 170),
              "Néctar": (190, 120, 230)}
MF_ACOES = ["atualizar", "gravar", "consumir", "repor"]
MF_TAREFAS = 3              # tarefas por abelha
MF_COLS = MF_TAREFAS + 1    # tempos da linha de execução (cada abelha tem 1 tempo livre)
MF_MAX_SOLUCOES = 3         # o sorteio só aceita partidas com poucas soluções (mais desafiador)
MF_VEL_EXEC = 0.6           # segundos para executar cada coluna

MF_CARD_W, MF_CARD_H = 112, 36
MF_ROT_W = 76               # coluna com o nome das abelhas
MF_GRADE_X = JANELA_P.left + 8 + MF_ROT_W
MF_GRADE_Y = JANELA_P.top + 78
MF_CEL_W = (JANELA_P.width - 16 - MF_ROT_W) // MF_COLS
MF_CEL_H = 42
MF_BOTAO_EXEC = pygame.Rect(0, 0, 200, 32)
MF_BOTAO_EXEC.center = (JANELA_P.centerx, JANELA_P.top + 314)

def mf_rect_cel(lin, col):
    return pygame.Rect(MF_GRADE_X + col * MF_CEL_W, MF_GRADE_Y + lin * MF_CEL_H, MF_CEL_W - 4, MF_CEL_H - 4)

def mf_rect_pilha(i):
    col, lin = i % 5, i // 5
    return pygame.Rect(JANELA_P.left + 8 + col * (MF_CARD_W + 2), JANELA_P.top + 212 + lin * 40,
                       MF_CARD_W, MF_CARD_H)

def mf_rect_cartao(t):
    if t["cel"] is None:
        return mf_rect_pilha(t["pilha"])
    r = pygame.Rect(0, 0, MF_CARD_W, MF_CARD_H)
    r.center = mf_rect_cel(*t["cel"]).center
    return r

def mf_cel_em(cursor):
    for lin in range(len(MF_ABELHAS)):
        for col in range(MF_COLS):
            if mf_rect_cel(lin, col).collidepoint(cursor):
                return lin, col
    return None

def mf_contar_solucoes(tarefas):
    """Conta quantas linhas do tempo válidas existem (testa o tempo livre de cada abelha)."""
    rec = {(t["abelha"], t["passo"]): t["recurso"] for t in tarefas}
    total = 0
    for folgas in itertools.product(range(MF_COLS), repeat=len(MF_ABELHAS)):
        ok = True
        for col in range(MF_COLS):
            usados = []
            for b, folga in enumerate(folgas):
                if col != folga:
                    passo = col + 1 - (1 if col > folga else 0)
                    usados.append(rec[(b, passo)])
            if len(usados) != len(set(usados)):
                ok = False
                break
        if ok:
            total += 1
    return total

def mf_gerar():
    """Sorteia as tarefas a partir de uma solução escondida (sempre existe pelo menos uma).
    Tenta várias vezes e fica com a partida que tem menos soluções (mais desafiadora)."""
    melhor, menos = None, None
    for _ in range(1500):
        tarefas = []
        for b in range(len(MF_ABELHAS)):
            folga = random.randrange(MF_COLS)
            cols = [c for c in range(MF_COLS) if c != folga]
            for passo, col in enumerate(cols, 1):
                tarefas.append({"abelha": b, "passo": passo, "col_sol": col, "recurso": None,
                                "acao": random.choice(MF_ACOES), "cel": None, "pilha": 0})
        for col in range(MF_COLS):              # na solução, nenhuma coluna repete recurso
            nessa = [t for t in tarefas if t["col_sol"] == col]
            for t, r in zip(nessa, random.sample(MF_RECURSOS, len(nessa))):
                t["recurso"] = r
        n = mf_contar_solucoes(tarefas)
        if menos is None or n < menos:
            melhor, menos = tarefas, n
        if n <= MF_MAX_SOLUCOES:
            break
    tarefas = melhor
    random.shuffle(tarefas)
    for i, t in enumerate(tarefas):
        t["pilha"] = i
    return tarefas

def criar_minigame_fluxo():
    mg = mg_novo()
    mg["itens"] = mf_gerar()
    mg["arrasto"] = None
    mg["exec"] = None           # execução em andamento: {"col", "t", "feitos"}
    mg["feitas"] = 0            # colunas já executadas sem conflito
    mg["erro_cels"] = set()
    mg["erro_ate"] = 0.0
    return mg

def mf_juntar(nomes):
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]

def mf_falha(mg, cels, texto):
    mg["exec"] = None
    mg["feitas"] = 0
    mg["erro_cels"] = set(cels)
    mg["erro_ate"] = mg["relogio"] + 1.8
    mg_erro(mg, texto, "Os recursos da colmeia foram corrompidos!")

def mf_executar_coluna(mg):
    e = mg["exec"]
    col = e["col"]
    nessa = sorted((t for t in mg["itens"] if t["cel"] and t["cel"][1] == col), key=lambda t: t["abelha"])

    # conflito: duas abelhas mexendo no mesmo recurso ao mesmo tempo
    por_rec = {}
    for t in nessa:
        por_rec.setdefault(t["recurso"], []).append(t)
    for rec, lista in por_rec.items():
        if len(lista) > 1:
            nomes = mf_juntar([MF_ABELHAS[t["abelha"]][0] for t in lista])
            mf_falha(mg, [t["cel"] for t in lista],
                     f"Conflito! As abelhas {nomes} mexeram em {rec} ao mesmo tempo. -1 vida")
            return

    # ordem: cada abelha faz a tarefa 1, depois a 2, depois a 3
    for t in nessa:
        b = t["abelha"]
        esperado = e["feitos"][b] + 1
        if t["passo"] != esperado:
            cels = [t["cel"]] + [x["cel"] for x in mg["itens"] if x["abelha"] == b and x["passo"] == esperado]
            mf_falha(mg, cels, f"Ordem errada! A abelha {MF_ABELHAS[b][0]} fez a tarefa {t['passo']} "
                               f"antes da {esperado}. -1 vida")
            return
        e["feitos"][b] = t["passo"]

    e["col"] += 1
    mg["feitas"] = e["col"]
    mg_acerto(mg, f"Tempo {col + 1} executado sem conflitos! +{MF_PTS}", MF_PTS)
    if e["col"] >= MF_COLS:
        mg["exec"] = None
        mg_encerrar(mg, True, "Todas as tarefas rodaram sem conflitos!", 1.2)

def atualizar_minigame_fluxo(mg, dt):
    dt = mg_passo(mg, dt)
    e = mg["exec"]
    if dt is None or e is None:
        return
    e["t"] += dt
    if e["t"] >= MF_VEL_EXEC:
        e["t"] = 0.0
        mf_executar_coluna(mg)

def clicar_minigame_fluxo(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    if mg["exec"] is not None:                       # executando: espera terminar
        return None
    if MF_BOTAO_EXEC.collidepoint(cursor):
        if all(t["cel"] for t in mg["itens"]):
            mg["exec"] = {"col": 0, "t": 0.0, "feitos": [0] * len(MF_ABELHAS)}
            mg["feitas"] = 0
            mg["erro_cels"] = set()
        else:
            mg_msg(mg, "Coloque todas as tarefas na linha do tempo antes de executar.", (240, 200, 90))
        return None
    for t in mg["itens"]:
        r = mf_rect_cartao(t)
        if r.collidepoint(cursor):
            mg["arrasto"] = {"item": t, "ox": cursor[0] - r.x, "oy": cursor[1] - r.y}
            mg["feitas"] = 0
            break
    return None

def soltar_minigame_fluxo(mg, cursor):
    a = mg["arrasto"]
    mg["arrasto"] = None
    if a is None or mg["fase"] != "jogando" or mg["exec"] is not None:
        return None
    t = a["item"]
    alvo = mf_cel_em(cursor)
    if alvo is None:                                 # soltou fora da grade: volta para a pilha
        t["cel"] = None
        return None
    if alvo[0] != t["abelha"]:
        mg_msg(mg, f"Essa tarefa é da abelha {MF_ABELHAS[t['abelha']][0]}: coloque na linha dela.",
               (240, 200, 90))
        return None
    ocupante = next((x for x in mg["itens"] if x["cel"] == alvo), None)
    if ocupante is t:
        return None
    if ocupante is not None:                         # troca de lugar com o cartão que estava lá
        ocupante["cel"] = t["cel"]
    t["cel"] = alvo
    return None

def mf_desenhar_cartao(surf, t, r, fundo=(70, 76, 98), borda=(140, 150, 170)):
    letra, cor_b = MF_ABELHAS[t["abelha"]]
    pygame.draw.rect(surf, fundo, r)
    faixa = pygame.Rect(r.left, r.top, 28, r.height)
    pygame.draw.rect(surf, cor_b, faixa)
    desenhar_texto(surf, fonte_mini, f"{letra}{t['passo']}", (30, 25, 20), faixa.center, "center")
    quad = pygame.Rect(faixa.right + 6, r.top + 7, 10, 10)
    pygame.draw.rect(surf, MF_COR_REC[t["recurso"]], quad)
    pygame.draw.rect(surf, (30, 25, 20), quad, width=1)
    desenhar_texto(surf, fonte_mini, t["recurso"], BRANCO, (quad.right + 6, quad.centery), "midleft")
    desenhar_texto(surf, fonte_micro, t["acao"], (170, 175, 190), (faixa.right + 6, r.top + 27), "midleft")
    pygame.draw.rect(surf, borda, r, width=2)

def desenhar_minigame_fluxo(surf, cursor, mg):
    executadas = sum(1 for t in mg["itens"] if t["cel"] and t["cel"][1] < mg["feitas"])
    mg_desenhar_base(surf, cursor, mg, f"Tarefas {executadas}/{len(mg['itens'])}", MF_VIDAS)
    T = JANELA_P.top
    jogando = mg["fase"] == "jogando"
    e = mg["exec"]
    arr = mg["arrasto"] if jogando and e is None else None
    livre = jogando and e is None and arr is None    # pode destacar cartões sob o mouse

    # mensagem ou dica
    if not mg_desenhar_msg(surf, mg, T + 38):
        dica = "Mesma coluna = mesmo tempo: sem recurso repetido e cada abelha na ordem 1, 2, 3."
        desenhar_texto(surf, fonte_que_cabe(dica, JANELA_P.width - 20, fonte_micro), dica,
                       (170, 175, 190), (JANELA_P.centerx, T + 48), "center")

    # colunas (tempos)
    for col in range(MF_COLS):
        fundo_col = pygame.Rect(MF_GRADE_X + col * MF_CEL_W - 2, MF_GRADE_Y - 18,
                                MF_CEL_W, len(MF_ABELHAS) * MF_CEL_H + 18)
        if col < mg["feitas"]:
            cor_f, cor_b = (38, 84, 52), VERDE
        elif e is not None and col == e["col"]:
            cor_f, cor_b = (74, 70, 40), (255, 225, 90)
        else:
            cor_f, cor_b = (36, 40, 54), (60, 66, 84)
        pygame.draw.rect(surf, cor_f, fundo_col)
        pygame.draw.rect(surf, cor_b, fundo_col, width=2)
        desenhar_texto(surf, fonte_micro, f"Tempo {col + 1}", cor_b if cor_b != (60, 66, 84) else (200, 200, 210),
                       (fundo_col.centerx, MF_GRADE_Y - 9), "center")

    # nomes das abelhas (linhas)
    for b, (letra, cor) in enumerate(MF_ABELHAS):
        cy = mf_rect_cel(b, 0).centery
        spr = SPRITES_DIR["abelha"]
        surf.blit(spr, spr.get_rect(midleft=(JANELA_P.left + 10, cy)))
        desenhar_texto(surf, fonte, letra, cor, (JANELA_P.left + 62, cy), "midleft", sombra=SOMBRA)

    # células (destaque de onde vai cair o cartão arrastado)
    alvo = mf_cel_em(cursor) if arr else None
    for lin in range(len(MF_ABELHAS)):
        for col in range(MF_COLS):
            r = mf_rect_cel(lin, col)
            if alvo == (lin, col):
                valido = lin == arr["item"]["abelha"]
                pygame.draw.rect(surf, (58, 78, 108) if valido else (90, 45, 50), r)
                pygame.draw.rect(surf, BRANCO if valido else VERMELHO, r, width=2)
            else:
                pygame.draw.rect(surf, (60, 66, 84), r, width=1)

    # pilha de tarefas
    for i in range(len(mg["itens"])):
        pygame.draw.rect(surf, (48, 53, 70), mf_rect_pilha(i), width=1)

    # cartões
    for t in mg["itens"]:
        if arr and arr["item"] is t:
            continue
        r = mf_rect_cartao(t)
        if t["cel"] and t["cel"][1] < mg["feitas"]:
            mf_desenhar_cartao(surf, t, r, (40, 100, 60), (90, 200, 110))
        elif livre and r.collidepoint(cursor):
            mf_desenhar_cartao(surf, t, r, COR_HOVER)
        else:
            mf_desenhar_cartao(surf, t, r)

    # células do conflito
    if mg["relogio"] < mg["erro_ate"]:
        for cel in mg["erro_cels"]:
            pygame.draw.rect(surf, VERMELHO, mf_rect_cel(*cel).inflate(2, 2), width=3)

    # cartão sendo arrastado
    if arr:
        r = pygame.Rect(cursor[0] - arr["ox"], cursor[1] - arr["oy"], MF_CARD_W, MF_CARD_H)
        pygame.draw.rect(surf, (20, 22, 30), r.move(4, 4))
        mf_desenhar_cartao(surf, arr["item"], r, (95, 110, 150), BRANCO)

    # botão executar
    cinza = dict(cor=(70, 74, 88), cor_hover=(70, 74, 88))
    if e is not None:
        desenhar_botao(surf, MF_BOTAO_EXEC, "Executando...", (-1, -1), fnt=fonte_peq, **cinza)
    elif all(t["cel"] for t in mg["itens"]):
        desenhar_botao(surf, MF_BOTAO_EXEC, "Executar", cursor if jogando else (-1, -1), fnt=fonte_peq,
                       cor=(50, 140, 80), cor_hover=(70, 175, 100))
    else:
        desenhar_botao(surf, MF_BOTAO_EXEC, "Executar", (-1, -1), fnt=fonte_peq, **cinza)

    mg_desenhar_flash(surf, mg)
    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Fluxo de abelhas", [
            "Três abelhas precisam mexer em recursos compartilhados. Cada cartão é uma tarefa: abelha, número da tarefa e recurso.",
            "Arraste cada cartão para a linha da sua abelha. Cartões na mesma coluna rodam ao mesmo tempo: não repita recurso na coluna e respeite a ordem 1, 2, 3.",
            f"Depois clique em EXECUTAR. 1 minuto e {MF_VIDAS} vidas: cada conflito = -1 vida. Fechar (X) = desistir (50%)."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Execução sem conflitos!", "Conflito de concorrência!")
# ======================================================================
# fim do minigame 6
# ======================================================================

# ======================================================================
# MINIGAME 7: RECONSTRUINDO O TRANSPORTE (Atomicidade - ACID)
# Uma abelha transporta mel de um depósito para outro. A transferência
# precisa ser ATÔMICA: ou acontece inteira (commit) ou é desfeita por
# completo (rollback). O jogador clica nas etapas na ordem certa; em
# algumas rodadas acontece uma falha simulada e ele precisa desfazer tudo.
# ======================================================================
MT_VIDAS = 3
MT_RODADAS = 4             # quantas transferências na partida
MT_FALHAS = ["transporte", "confirmar"]   # tipos de falha (cada um aparece em uma rodada)
MT_CAP = 120               # quantidade de mel que enche o pote inteiro (só visual)
MT_DUR_VOO = 1.3           # segundos do voo da abelha
MT_PAUSA_RODADA = 1.2      # pausa entre uma transferência e outra
MT_PASSOS = 5              # iniciar, retirar, transportar, adicionar, confirmar

MT_CENA = pygame.Rect(JANELA_P.left + 2, JANELA_P.top + 56, JANELA_P.width - 4, 150)
MT_CHAO = JANELA_P.top + 190
MT_POTE_X = [JANELA_P.left + 70, JANELA_P.right - 70]     # centro dos depósitos A e B
MT_VOO_Y = JANELA_P.top + 128                              # altura da abelha parada
MT_LOG = pygame.Rect(0, 0, 220, 46)
MT_LOG.midtop = (JANELA_P.centerx, JANELA_P.top + 140)

FLASH_MT = pygame.Surface(MT_CENA.size)
FLASH_MT.fill((255, 40, 40))

def mt_rect_botao(slot):
    """Slots 0 a 4: etapas (embaralhadas a cada rodada). Slot 5: desfazer (rollback)."""
    col, lin = slot % 3, slot // 3
    return pygame.Rect(JANELA_P.left + 8 + col * 190, JANELA_P.top + 214 + lin * 38, 184, 32)

def mt_rodada(mg):
    return mg["rodadas"][mg["r"]]

def mt_nome_passo(mg, i):
    r = mt_rodada(mg)
    o, d = "AB"[r["orig"]], "AB"[1 - r["orig"]]
    return ["Iniciar transação", f"Retirar {r['qtd']} de {o}", "Transportar o mel",
            f"Adicionar {r['qtd']} em {d}", "Confirmar (commit)"][i]

def mt_nova_rodada(mg):
    r = mt_rodada(mg)
    if mg["dep"][r["orig"]] < 25:                  # origem quase vazia: inverte o sentido
        r["orig"] = 1 - r["orig"]
    r["qtd"] = random.choice(range(10, min(40, mg["dep"][r["orig"]] - 10) + 1, 5))
    mg["feitos"] = 0                               # próxima etapa a executar
    mg["snap"] = None                              # estado salvo no início da transação
    mg["carga"] = 0
    mg["p"] = 0.0                                  # posição da abelha no caminho (0 = origem, 1 = destino)
    mg["anim"] = None
    mg["falhou"] = None
    mg["gota"] = None
    mg["log"] = []
    mg["slots"] = random.sample(range(MT_PASSOS), MT_PASSOS)   # slots[k] = etapa no botão k
    mg["total_ini"] = sum(mg["dep"])

def criar_minigame_atomicidade():
    mg = mg_novo()
    rodadas = [{"orig": random.randrange(2), "qtd": 0, "falha": None, "resultado": None}
               for _ in range(MT_RODADAS)]
    for k, tipo in zip(random.sample(range(MT_RODADAS), len(MT_FALHAS)), MT_FALHAS):
        rodadas[k]["falha"] = tipo
    mg["rodadas"] = rodadas
    mg["r"] = 0
    mg["dep"] = [random.randrange(50, 85, 5), random.randrange(50, 85, 5)]
    mg["entre"] = 0.0
    mt_nova_rodada(mg)
    return mg

def mt_registrar(mg, texto):
    mg["log"].append(texto)

def mt_fim_rodada(mg, resultado):
    mt_rodada(mg)["resultado"] = resultado
    if mg["r"] >= MT_RODADAS - 1:
        mg_encerrar(mg, True, "Todas as transferências foram atômicas!", 1.4)
    else:
        mg["entre"] = MT_PAUSA_RODADA

def mt_falha(mg, texto):
    mg["flash"] = 0.3
    mg_msg(mg, texto, VERMELHO, 3.5)

def mt_motivo_derrota():
    return "O estoque de mel ficou inconsistente!"

def mt_clicar_passo(mg, i):
    if mg["falhou"]:
        mg_erro(mg, "Houve uma falha! Não continue: desfaça a transação (rollback). -1 vida", mt_motivo_derrota())
        return
    if i < mg["feitos"]:
        return                                     # etapa já feita
    if i != mg["feitos"]:
        mg_erro(mg, "Ordem errada! Essa etapa não pode ser feita agora. -1 vida", mt_motivo_derrota())
        return

    r = mt_rodada(mg)
    o, d = r["orig"], 1 - r["orig"]
    mg["feitos"] += 1
    mg["pontos"] += 2
    if i == 0:
        mg["snap"] = mg["dep"][:]
        mt_registrar(mg, f"BEGIN (A={mg['dep'][0]}, B={mg['dep'][1]})")
    elif i == 1:
        mg["dep"][o] -= r["qtd"]
        mg["carga"] = r["qtd"]
        mt_registrar(mg, f"{'AB'[o]}: -{r['qtd']} (agora {mg['dep'][o]})")
    elif i == 2:
        mg["anim"] = {"t": 0.0}
    elif i == 3:
        mg["dep"][d] += r["qtd"]
        mg["carga"] = 0
        mt_registrar(mg, f"{'AB'[d]}: +{r['qtd']} (agora {mg['dep'][d]})")
    elif i == 4:
        if r["falha"] == "confirmar":
            mg["falhou"] = "confirmar"
            mt_registrar(mg, "ERRO: sistema caiu antes do COMMIT")
            mt_falha(mg, "FALHA! O sistema caiu antes de confirmar. Nada foi salvo!")
        else:
            mt_registrar(mg, "COMMIT")
            mg_acerto(mg, "Transferência concluída por inteiro! +10", 10)
            mt_fim_rodada(mg, "concluida")

def mt_rollback(mg):
    if mg["feitos"] == 0:
        mg_msg(mg, "Nenhuma transação em andamento.", (200, 200, 210), 1.4)
        return
    if not mg["falhou"]:
        mg_erro(mg, "Não houve falha! A transferência deveria ser concluída. -1 vida", mt_motivo_derrota())
        return
    mg["dep"] = mg["snap"][:]
    mg["carga"] = 0
    mg["p"] = 0.0
    mg["gota"] = None
    mg["falhou"] = None
    mt_registrar(mg, "ROLLBACK: estado inicial restaurado")
    mg_acerto(mg, "Rollback! Os depósitos voltaram ao estado inicial. +10", 10)
    mt_fim_rodada(mg, "revertida")

def atualizar_minigame_atomicidade(mg, dt):
    dt = mg_passo(mg, dt)
    if dt is None:
        return

    # voo da abelha
    a = mg["anim"]
    if a is not None:
        a["t"] += dt
        mg["p"] = min(1.0, a["t"] / MT_DUR_VOO)
        if mt_rodada(mg)["falha"] == "transporte" and mg["p"] >= 0.5:
            mg["p"] = 0.5
            mg["anim"] = None
            mg["falhou"] = "transporte"
            x, y = mt_pos_abelha(mg)
            mg["gota"] = {"x": x, "y": y + 16.0, "vy": 0.0, "qtd": mg["carga"]}
            mg["carga"] = 0
            mt_registrar(mg, "ERRO: falha no meio do transporte")
            mt_falha(mg, "FALHA! A abelha caiu no meio do caminho e o mel se perdeu!")
        elif mg["p"] >= 1.0:
            mg["anim"] = None
            mt_registrar(mg, "Mel chegou ao destino")

    # gota de mel caindo
    g = mg["gota"]
    if g is not None and g["y"] < MT_CHAO - 4:
        g["vy"] += 600 * dt
        g["y"] = min(MT_CHAO - 4.0, g["y"] + g["vy"] * dt)

    # pausa entre rodadas
    if mg["entre"] > 0:
        mg["entre"] -= dt
        if mg["entre"] <= 0:
            mg["r"] += 1
            mt_nova_rodada(mg)

def clicar_minigame_atomicidade(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    if mg["anim"] is not None or mg["entre"] > 0:   # esperando o voo ou a próxima rodada
        return None
    if mt_rect_botao(5).collidepoint(cursor):
        mt_rollback(mg)
        return None
    for slot, i in enumerate(mg["slots"]):
        if mt_rect_botao(slot).collidepoint(cursor):
            mt_clicar_passo(mg, i)
            break
    return None

# ---------- desenho do minigame da atomicidade ----------
def mt_pos_abelha(mg):
    o = mt_rodada(mg)["orig"]
    dirx = 1 if o == 0 else -1
    x0 = MT_POTE_X[o] + dirx * 80
    x1 = MT_POTE_X[1 - o] - dirx * 80
    p = mg["p"]
    return x0 + (x1 - x0) * p, MT_VOO_Y - math.sin(math.pi * p) * 20

def mt_desenhar_pote(surf, idx, qtd, papel):
    cx = MT_POTE_X[idx]
    T = JANELA_P.top
    pote = pygame.Rect(cx - 48, T + 90, 96, MT_CHAO - (T + 90))
    pygame.draw.rect(surf, (40, 50, 70), pote)
    h = int((pote.height - 6) * max(0, min(qtd, MT_CAP)) / MT_CAP)
    if h > 0:
        mel = pygame.Rect(pote.left + 3, pote.bottom - 3 - h, pote.width - 6, h)
        pygame.draw.rect(surf, (235, 160, 40), mel)
        pygame.draw.rect(surf, (250, 205, 90), (mel.left, mel.top, mel.width, 3))
    pygame.draw.rect(surf, (200, 220, 235), pote, width=3)
    pygame.draw.rect(surf, (230, 240, 250), (pote.left + 8, pote.top + 8, 4, pote.height - 20))   # brilho
    pygame.draw.rect(surf, (130, 80, 30), (cx - 54, T + 82, 108, 10))                            # tampa
    cor = (255, 225, 90) if papel == "origem" else (130, 200, 250)
    desenhar_texto(surf, fonte_mini, f"Depósito {'AB'[idx]}", cor, (cx, T + 72), "center", sombra=SOMBRA)
    desenhar_texto(surf, fonte_hud, str(qtd), BRANCO, (cx, pote.centery), "center", sombra=SOMBRA)
    desenhar_texto(surf, fonte_micro, papel, cor, (cx, MT_CHAO + 8), "center", sombra=(40, 90, 40))

def mt_desenhar_cena(surf, mg):
    clip_ant = surf.get_clip()
    surf.set_clip(MT_CENA.clip(clip_ant))
    T = JANELA_P.top
    r = mt_rodada(mg)

    # céu e grama
    cores_ceu = [(104, 180, 238), (130, 196, 243), (158, 212, 247), (188, 228, 250)]
    alt = (MT_CHAO - MT_CENA.top) // len(cores_ceu) + 1
    for i, cor in enumerate(cores_ceu):
        pygame.draw.rect(surf, cor, (MT_CENA.left, MT_CENA.top + i * alt, MT_CENA.width, alt))
    pygame.draw.rect(surf, (88, 160, 72), (MT_CENA.left, MT_CHAO, MT_CENA.width, MT_CENA.bottom - MT_CHAO))
    pygame.draw.rect(surf, (120, 190, 90), (MT_CENA.left, MT_CHAO, MT_CENA.width, 3))

    # depósitos
    mt_desenhar_pote(surf, r["orig"], mg["dep"][r["orig"]], "origem")
    mt_desenhar_pote(surf, 1 - r["orig"], mg["dep"][1 - r["orig"]], "destino")

    # informações da transferência
    seta = "A -> B" if r["orig"] == 0 else "B -> A"
    desenhar_texto(surf, fonte_mini, f"Transferência {mg['r'] + 1}/{MT_RODADAS}: {r['qtd']} de mel  {seta}",
                   BRANCO, (JANELA_P.centerx, T + 66), "center", sombra=SOMBRA)
    total = sum(mg["dep"]) + mg["carga"]
    if mg["falhou"]:
        estado, cor_e = "FALHOU", VERMELHO
    elif mg["feitos"] > 0 and mg["feitos"] < MT_PASSOS:
        estado, cor_e = "aberta", (255, 225, 90)
    else:
        estado, cor_e = "fechada", BRANCO
    t1 = f"Total: {total}" + ("" if total == mg["total_ini"] else " (mel perdido!)")
    r1 = desenhar_texto(surf, fonte_micro, t1, BRANCO if total == mg["total_ini"] else VERMELHO,
                        (JANELA_P.centerx - 6, T + 84), "midright", sombra=SOMBRA)
    r2 = desenhar_texto(surf, fonte_micro, "  |  Transação: ", BRANCO, (r1.right, T + 84), "midleft", sombra=SOMBRA)
    desenhar_texto(surf, fonte_micro, estado, cor_e, (r2.right, T + 84), "midleft", sombra=SOMBRA)

    # registro (log) da transação
    pygame.draw.rect(surf, (25, 28, 36), MT_LOG)
    pygame.draw.rect(surf, (120, 130, 150), MT_LOG, width=2)
    passo_l = fonte_micro.get_linesize()
    linhas = mg["log"][-3:] if mg["log"] else ["Registro vazio"]
    for k, linha in enumerate(linhas):
        cor = VERMELHO if linha.startswith("ERRO") else (VERDE if linha.startswith(("COMMIT", "ROLLBACK")) else (200, 200, 210))
        desenhar_texto(surf, fonte_que_cabe(linha, MT_LOG.width - 12, fonte_micro), linha, cor,
                       (MT_LOG.left + 6, MT_LOG.top + 4 + k * passo_l))

    # mel que caiu
    g = mg["gota"]
    if g is not None:
        if g["y"] >= MT_CHAO - 4:
            pygame.draw.ellipse(surf, (235, 160, 40), (g["x"] - 16, MT_CHAO - 5, 32, 8))
        else:
            pygame.draw.circle(surf, (235, 160, 40), (int(g["x"]), int(g["y"])), 7)

    # abelha
    bx, by = mt_pos_abelha(mg)
    sprites = SPRITES_DIR if r["orig"] == 0 else SPRITES_ESQ
    if mg["falhou"] == "transporte":
        spr = pygame.transform.flip(sprites["abelha"], False, True)       # tonta, de cabeça para baixo
        balanco = 0
    else:
        spr = sprites["abelha"]
        balanco = math.sin(mg["relogio"] * 10) * 3
    bx, by = int(bx), int(by + balanco)
    surf.blit(spr, spr.get_rect(center=(bx, by)))
    if mg["carga"] > 0:                                                # mel que ela carrega
        pygame.draw.circle(surf, (255, 200, 60), (bx, by + 18), 9)
        pygame.draw.circle(surf, (170, 110, 20), (bx, by + 18), 9, width=1)
        desenhar_texto(surf, fonte_micro, str(mg["carga"]), (40, 25, 10), (bx, by + 18), "center")
    if mg["falhou"] and int(mg["relogio"] * 4) % 2 == 0:
        desenhar_texto(surf, fonte_titulo, "!", VERMELHO, (bx, by - 24), "center", sombra=SOMBRA)

    if mg["flash"] > 0:
        FLASH_MT.set_alpha(int(110 * mg["flash"] / 0.3))
        surf.blit(FLASH_MT, MT_CENA.topleft)
    surf.set_clip(clip_ant)

def desenhar_minigame_atomicidade(surf, cursor, mg):
    mg_desenhar_base(surf, cursor, mg, f"Transferências {mg['r'] + 1}/{MT_RODADAS}", MT_VIDAS)
    T = JANELA_P.top
    ativo = mg["fase"] == "jogando" and mg["anim"] is None and mg["entre"] <= 0

    if not mg_desenhar_msg(surf, mg, T + 38):
        desenhar_texto(surf, fonte_micro, "Execute as etapas na ordem certa. Se houver falha, desfaça tudo (rollback).",
                       (170, 175, 190), (JANELA_P.centerx, T + 48), "center")

    mt_desenhar_cena(surf, mg)

    # botões das etapas (embaralhados)
    for slot, i in enumerate(mg["slots"]):
        rb = mt_rect_botao(slot)
        nome = mt_nome_passo(mg, i)
        if i < mg["feitos"]:
            fundo, borda = (40, 100, 60), VERDE
        elif not ativo:
            fundo, borda = (70, 74, 88), (120, 125, 140)
        else:
            fundo = (80, 130, 220) if rb.collidepoint(cursor) else (60, 100, 180)
            borda = BRANCO
        pygame.draw.rect(surf, fundo, rb)
        pygame.draw.rect(surf, borda, rb, width=2)
        desenhar_texto(surf, fonte_que_cabe(nome, rb.width - 12, fonte_peq, fonte_mini, fonte_micro),
                       nome, BRANCO, rb.center, "center")

    # botão desfazer (rollback)
    rb = mt_rect_botao(5)
    if not ativo:
        fundo = (90, 60, 64)
    else:
        fundo = (210, 80, 80) if rb.collidepoint(cursor) else (170, 60, 60)
    pygame.draw.rect(surf, fundo, rb)
    piscar = mg["falhou"] and int(mg["relogio"] * 4) % 2 == 0
    pygame.draw.rect(surf, (255, 225, 90) if piscar else BRANCO, rb, width=3 if piscar else 2)
    txt_rb = "Desfazer (rollback)"
    desenhar_texto(surf, fonte_que_cabe(txt_rb, rb.width - 12, fonte_peq, fonte_mini, fonte_micro),
                   txt_rb, BRANCO, rb.center, "center")

    # situação de cada transferência
    for k, rod in enumerate(mg["rodadas"]):
        rr = pygame.Rect(JANELA_P.left + 8 + k * 144, T + 298, 136, 28)
        if rod["resultado"] == "concluida":
            txt, cor = "Concluída", VERDE
        elif rod["resultado"] == "revertida":
            txt, cor = "Revertida", (130, 200, 250)
        elif k == mg["r"]:
            txt, cor = "Em andamento", (255, 225, 90)
        else:
            txt, cor = "Aguardando", (120, 125, 140)
        pygame.draw.rect(surf, (36, 40, 54), rr)
        pygame.draw.rect(surf, cor, rr, width=2)
        desenhar_texto(surf, fonte_mini, f"{k + 1}. {txt}", cor, rr.center, "center")

    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Reconstruindo o transporte", [
            "Uma abelha leva mel de um depósito para outro. A transferência precisa ser ATÔMICA: acontece inteira ou não acontece.",
            "Clique nas etapas na ordem certa (os botões mudam de lugar). Se ocorrer uma falha, clique em DESFAZER (rollback).",
            f"{MT_RODADAS} transferências, 1 minuto e {MT_VIDAS} vidas. Etapa fora de ordem ou seguir após falha = -1 vida."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Transporte confiável!", "Mel perdido no caminho!")
# ======================================================================
# fim do minigame 7
# ======================================================================

# ======================================================================
# MINIGAME 8: BLOQUEANDO A FALHA (Circuit Breaker)
# Vários setores conversam com a Central. Um setor começa a falhar e as
# abelhas continuam tentando falar com ele, sobrecarregando a colmeia.
# O jogador acha a conexão com falha (luz vermelha) e clica nela para
# interromper (abrir o circuito). Depois que o setor se recupera (luz azul),
# clica de novo para restabelecer a comunicação (fechar o circuito).
# ======================================================================
CB_VIDAS = 3
CB_INCIDENTES = 3          # quantas falhas precisam ser contidas
CB_RECUPERACAO = 5.0       # segundos que o setor leva para se recuperar com o circuito aberto
CB_PRIMEIRA_FALHA = 2.0    # segundos até a primeira falha
CB_ENTRE_FALHAS = (2.0, 3.5)   # intervalo sorteado entre uma falha e a próxima
CB_LENTOS = 2              # conexões saudáveis que ficam lentas (amarelas) por causa da sobrecarga
CB_DANO_FALHA = 9.0        # saúde perdida por segundo enquanto a conexão com falha está ativa
CB_DANO_ISOLADO = 4.0      # saúde perdida por segundo se o setor recuperado continua desligado
CB_RECUPERA = 4.0          # saúde recuperada por segundo quando está tudo sob controle
CB_SETORES = ["Portaria", "Armazém", "Berçário", "Rainha", "Pesquisa", "Mercado"]
CB_CENTRO = (JANELA_P.centerx, JANELA_P.top + 170)
CB_RAIO_X, CB_RAIO_Y = 220, 85
CB_NO_R = 18
CB_BARRA = pygame.Rect(JANELA_P.left + 150, JANELA_P.top + 298, 200, 12)

def cb_pos(k):
    """Posição do setor k (0 a 5) em volta da Central."""
    ang = math.radians(30 + 60 * k)
    return (int(CB_CENTRO[0] + CB_RAIO_X * math.cos(ang)), int(CB_CENTRO[1] + CB_RAIO_Y * math.sin(ang)))

def cb_dist_segmento(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    comp2 = dx * dx + dy * dy
    f = 0.0 if comp2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / comp2))
    return math.hypot(p[0] - (ax + dx * f), p[1] - (ay + dy * f))

def cb_conexao_em(cursor, folga=12):
    """Conexão (setor) mais perto do cursor, ou None."""
    melhor, dist_melhor = None, folga
    for k in range(len(CB_SETORES)):
        d = cb_dist_segmento(cursor, cb_pos(k), CB_CENTRO)
        if d <= dist_melhor and math.hypot(cursor[0] - CB_CENTRO[0], cursor[1] - CB_CENTRO[1]) > 26:
            melhor, dist_melhor = k, d
    return melhor

def criar_minigame_circuito():
    mg = mg_novo()
    mg["conns"] = [{"estado": "ok", "t": 0.0} for _ in CB_SETORES]   # ok | falha | aberto | pronto
    mg["lentos"] = []
    mg["saude"] = 100.0
    mg["resolvidos"] = 0
    mg["proximo_em"] = CB_PRIMEIRA_FALHA
    mg["ultimo"] = None
    return mg

def cb_iniciar_falha(mg):
    opcoes = [k for k in range(len(CB_SETORES)) if k != mg["ultimo"]]
    k = random.choice(opcoes)
    mg["ultimo"] = k
    mg["conns"][k]["estado"] = "falha"
    outros = [j for j in range(len(CB_SETORES)) if j != k]
    mg["lentos"] = random.sample(outros, CB_LENTOS)
    mg_msg(mg, "Alerta! A colmeia está ficando lenta. Ache a causa!", (240, 170, 70), 2.0)

def atualizar_minigame_circuito(mg, dt):
    dt = mg_passo(mg, dt)
    if dt is None:
        return
    estados = [c["estado"] for c in mg["conns"]]

    # saúde da colmeia
    if "falha" in estados:
        mg["saude"] -= CB_DANO_FALHA * dt
    if "pronto" in estados:
        mg["saude"] -= CB_DANO_ISOLADO * dt
    if "falha" not in estados and "pronto" not in estados:
        mg["saude"] = min(100.0, mg["saude"] + CB_RECUPERA * dt)
    if mg["saude"] <= 0:
        mg["saude"] = 0.0
        mg_encerrar(mg, False, "As falhas derrubaram a colmeia inteira!")
        return

    # setores em recuperação (circuito aberto)
    for k, c in enumerate(mg["conns"]):
        if c["estado"] == "aberto":
            c["t"] -= dt
            if c["t"] <= 0:
                c["estado"] = "pronto"
                mg_msg(mg, f"{CB_SETORES[k]} se recuperou! Clique na conexão para religar.", (130, 200, 250), 2.5)

    # próxima falha (só quando a anterior foi resolvida)
    if all(e == "ok" for e in estados) and mg["resolvidos"] < CB_INCIDENTES:
        mg["proximo_em"] -= dt
        if mg["proximo_em"] <= 0:
            cb_iniciar_falha(mg)

def clicar_minigame_circuito(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    k = cb_conexao_em(cursor)
    if k is None:
        return None
    c = mg["conns"][k]
    nome = CB_SETORES[k]
    if c["estado"] == "ok":
        if k in mg["lentos"] and any(x["estado"] == "falha" for x in mg["conns"]):
            mg_erro(mg, f"{nome} está lento por causa da sobrecarga, mas não é a causa! -1 vida",
                    "Conexões saudáveis foram cortadas!")
        else:
            mg_erro(mg, f"A conexão com {nome} estava saudável! -1 vida", "Conexões saudáveis foram cortadas!")
    elif c["estado"] == "falha":
        c["estado"], c["t"] = "aberto", CB_RECUPERACAO
        mg["lentos"] = []
        mg_acerto(mg, f"Circuito aberto! Chamadas para {nome} interrompidas. +10", 10)
    elif c["estado"] == "aberto":
        mg_msg(mg, f"{nome} ainda está se recuperando ({math.ceil(c['t'])}s).", (200, 200, 210), 1.2)
    elif c["estado"] == "pronto":
        c["estado"] = "ok"
        mg["resolvidos"] += 1
        mg["proximo_em"] = random.uniform(*CB_ENTRE_FALHAS)
        mg_acerto(mg, f"Comunicação com {nome} restabelecida! +10", 10)
        if mg["resolvidos"] >= CB_INCIDENTES:
            mg_encerrar(mg, True, "As falhas foram contidas sem derrubar a colmeia!", 1.2)
    return None

# ---------- desenho do minigame do circuit breaker ----------
def cb_ponto(a, b, f):
    return int(a[0] + (b[0] - a[0]) * f), int(a[1] + (b[1] - a[1]) * f)

def cb_desenhar_pulsos(surf, mg, s, cor, vel, gap, falha=False):
    """Mensagens andando pela conexão (desenhadas a partir do relógio, sem guardar estado)."""
    comp = math.hypot(CB_CENTRO[0] - s[0], CB_CENTRO[1] - s[1])
    n = int(comp // gap) + 1
    for j in range(n):
        d = (mg["relogio"] * vel + j * gap) % (n * gap)
        if d > comp:
            continue
        f = d / comp
        if falha:                                   # pedidos da Central que morrem antes de chegar
            if f > 0.72:
                continue
            pygame.draw.circle(surf, cor, cb_ponto(CB_CENTRO, s, f), 4)
        elif j % 2 == 0:                            # pedidos indo para a Central
            pygame.draw.circle(surf, cor, cb_ponto(s, CB_CENTRO, f), 3)
        else:                                       # respostas voltando
            pygame.draw.circle(surf, (235, 240, 250), cb_ponto(CB_CENTRO, s, f), 3)
    if falha and int(mg["relogio"] * 6) % 2 == 0:  # pedidos falhando
        x, y = cb_ponto(CB_CENTRO, s, 0.76)
        desenhar_x(surf, pygame.Rect(x - 7, y - 7, 14, 14), (255, 90, 90), margem=0, largura=3)

def desenhar_minigame_circuito(surf, cursor, mg):
    mg_desenhar_base(surf, cursor, mg, f"Falhas contidas {mg['resolvidos']}/{CB_INCIDENTES}", CB_VIDAS)
    T = JANELA_P.top
    jogando = mg["fase"] == "jogando"
    pisca = int(mg["relogio"] * 4) % 2 == 0
    houve_falha = any(c["estado"] == "falha" for c in mg["conns"])

    if not mg_desenhar_msg(surf, mg, T + 38):
        dica = "Clique na conexão que causa as falhas. Religue quando o setor se recuperar."
        desenhar_texto(surf, fonte_que_cabe(dica, JANELA_P.width - 20, fonte_micro), dica,
                       (170, 175, 190), (JANELA_P.centerx, T + 48), "center")

    hover = cb_conexao_em(cursor) if jogando else None

    # conexões
    for k, c in enumerate(mg["conns"]):
        s = cb_pos(k)
        meio = cb_ponto(s, CB_CENTRO, 0.5)
        e = c["estado"]
        lento = e == "ok" and houve_falha and k in mg["lentos"]
        if k == hover:
            pygame.draw.line(surf, BRANCO, s, CB_CENTRO, 10)
        if e == "ok":
            pygame.draw.line(surf, (200, 170, 60) if lento else (95, 105, 130), s, CB_CENTRO, 5)
            if lento:
                cb_desenhar_pulsos(surf, mg, s, (250, 210, 80), 28, 40)
            else:
                cb_desenhar_pulsos(surf, mg, s, (255, 230, 140), 110, 40)
            cor_luz = (240, 200, 60) if lento else (80, 210, 100)
        elif e == "falha":
            pygame.draw.line(surf, (230, 60, 60) if pisca else (120, 40, 40), s, CB_CENTRO, 5)
            cb_desenhar_pulsos(surf, mg, s, (255, 120, 120), 140, 30, falha=True)
            cor_luz = (255, 60, 60) if pisca else (120, 30, 30)
        elif e == "aberto":
            desenhar_tracejado(surf, (110, 115, 130), s, CB_CENTRO, 3)
            cor_luz = (90, 95, 110)
        else:  # pronto
            desenhar_tracejado(surf, (130, 200, 250) if pisca else (70, 110, 150), s, CB_CENTRO, 3)
            cor_luz = (130, 200, 250) if pisca else (60, 100, 150)

        # luz da conexão
        pygame.draw.circle(surf, (20, 22, 30), meio, 12)
        pygame.draw.circle(surf, cor_luz, meio, 9)
        if e == "aberto":
            desenhar_texto(surf, fonte_micro, str(math.ceil(c["t"])), BRANCO, meio, "center")
        elif e == "pronto":
            desenhar_texto(surf, fonte_micro, "religar", (130, 200, 250), (meio[0], meio[1] - 18), "center", sombra=SOMBRA)
        elif e == "falha" and pisca:
            desenhar_texto(surf, fonte_peq, "!", BRANCO, meio, "center")

    # setores
    for k, nome in enumerate(CB_SETORES):
        x, y = cb_pos(k)
        e = mg["conns"][k]["estado"]
        if e == "falha":
            cor = (220, 60, 60) if pisca else (150, 40, 40)
        elif e == "aberto":
            cor = (90, 95, 110)
        elif e == "pronto":
            cor = (70, 170, 110)
        else:
            cor = (60, 100, 180)
        pygame.draw.circle(surf, cor, (x, y), CB_NO_R)
        pygame.draw.circle(surf, (210, 215, 225), (x, y), CB_NO_R, 2)
        if e == "aberto":
            desenhar_texto(surf, fonte_micro, "zZ", BRANCO, (x, y), "center")
        if abs(x - CB_CENTRO[0]) < 5:                # setores de cima e de baixo: nome ao lado
            desenhar_texto(surf, fonte_micro, nome, BRANCO, (x + CB_NO_R + 8, y), "midleft", sombra=SOMBRA)
        else:
            desenhar_texto(surf, fonte_micro, nome, BRANCO, (x, y + CB_NO_R + 10), "center", sombra=SOMBRA)

    # Central (fica laranja quando está sobrecarregada)
    cor_anel = (240, 150, 60) if houve_falha and pisca else (210, 215, 225)
    pygame.draw.circle(surf, (240, 190, 60), CB_CENTRO, 24)
    pygame.draw.circle(surf, cor_anel, CB_CENTRO, 24, 3)
    desenhar_texto(surf, fonte_micro, "Central", (40, 25, 10), CB_CENTRO, "center")

    # saúde da colmeia e legenda
    pygame.draw.line(surf, COR_BORDA, (JANELA_P.left + 2, T + 288), (JANELA_P.right - 2, T + 288), 1)
    desenhar_texto(surf, fonte_mini, "Saúde da colmeia", BRANCO, (CB_BARRA.left - 10, CB_BARRA.centery), "midright")
    pygame.draw.rect(surf, (20, 22, 30), CB_BARRA)
    s = mg["saude"]
    cor_s = VERDE if s > 60 else ((240, 200, 60) if s > 30 else VERMELHO)
    pygame.draw.rect(surf, cor_s, (CB_BARRA.left, CB_BARRA.top, int(CB_BARRA.width * s / 100), CB_BARRA.height))
    pygame.draw.rect(surf, (200, 205, 215), CB_BARRA, width=2)
    desenhar_texto(surf, fonte_mini, f"{int(math.ceil(s))}%", cor_s, (CB_BARRA.right + 10, CB_BARRA.centery), "midleft")

    x = JANELA_P.left + 24
    for cor, txt in (((80, 210, 100), "normal"), ((240, 200, 60), "lenta"), ((255, 60, 60), "com falha"),
                     ((90, 95, 110), "interrompida"), ((130, 200, 250), "pronta p/ religar")):
        pygame.draw.circle(surf, cor, (x, T + 322), 5)
        r = desenhar_texto(surf, fonte_micro, txt, (190, 195, 205), (x + 10, T + 322), "midleft")
        x = r.right + 22

    mg_desenhar_flash(surf, mg)
    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Bloqueando a falha", [
            "Vários setores conversam com a Central. Um deles vai começar a falhar, e as abelhas continuam tentando falar com ele, deixando a colmeia lenta.",
            "Ache a conexão com luz VERMELHA (a causa) e clique nela para interromper. As amarelas só estão lentas por causa da sobrecarga.",
            f"Quando o setor se recuperar (luz azul), clique para religar. {CB_INCIDENTES} falhas, 1 minuto e {CB_VIDAS} vidas. Conexão errada = -1 vida."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Falha contida!", "Colmeia sobrecarregada!")
# ======================================================================
# fim do minigame 8
# ======================================================================

# ======================================================================
# MINIGAME 9: COFRE SECRETO (Hash e proteção de senhas)
# Cartões com diferentes jeitos de guardar senhas. O jogador arrasta cada
# um para ARMAZENAMENTO SEGURO ou ARMAZENAMENTO INSEGURO. Cada cartão mostra
# como a senha "mel123" ficaria gravada no banco.
# ======================================================================
MH_VIDAS = 3
MH_PTS = 10
MH_SEGUROS = 3             # quantos cartões seguros vêm na partida
MH_INSEGUROS = 5           # quantos inseguros (o "Texto puro" sempre vem)
# (nome, é seguro?, como a senha fica gravada, explicação)
MH_METODOS = [
    ("Texto puro", False, "mel123", "Texto puro: qualquer um que acessar o banco lê a senha!"),
    ("Só esconder na tela", False, "mel123 (tela: ******)", "Esconder com **** só muda a tela: no banco a senha continua legível."),
    ("MD5 sem salt", False, "5f4dcc3b5aa765d6...", "MD5 é rápido demais e já foi quebrado: não serve para senhas."),
    ("SHA-1 sem salt", False, "7c4a8d09ca3762af...", "SHA-1 sem salt é rápido e cai com tabelas de hashes prontas."),
    ("SHA-256 sem salt", False, "a665a45920422f9d...", "Sem salt, senhas iguais geram o mesmo hash e é rápido de testar."),
    ("Base64", False, "bWVsMTIz", "Base64 é só codificação: qualquer um desfaz e lê a senha."),
    ("Senha ao contrário", False, "321lem", "Inverter a senha não protege nada."),
    ("Senha em números", False, "109101108049050051", "Trocar letras por números é reversível: não protege."),
    ("AES c/ chave no código", False, "U2FsdGVkX1+q8...", "Quem achar a chave no código descobre todas as senhas."),
    ("Mesmo salt para todos", False, "sha256(\"sal\"+senha)", "Salt repetido e hash rápido: dá para atacar todas de uma vez."),
    ("bcrypt + salt", True, "$2b$12$Kp9xW1...", "bcrypt é um hash lento, feito para senhas, com salt único."),
    ("Argon2id + salt", True, "$argon2id$v=19$m=65536...", "Argon2id é o hash moderno para senhas, com salt único."),
    ("scrypt + salt", True, "$scrypt$ln=15,r=8...", "scrypt gasta muita memória e usa salt: muito difícil de quebrar."),
    ("PBKDF2 + salt", True, "pbkdf2:600000$Qx...", "PBKDF2 com centenas de milhares de iterações e salt único."),
]
MH_ZONAS = [("Armazenamento inseguro", False, (235, 90, 90)), ("Armazenamento seguro", True, (90, 200, 110))]
MH_ZONA_W, MH_ZONA_H = 236, 144
MH_CARD_W, MH_CARD_H = 138, 40
MH_COFRE = pygame.Rect(0, 0, 76, 144)
MH_COFRE.midtop = (JANELA_P.centerx, JANELA_P.top + 58)

def mh_rect_zona(z):
    x = JANELA_P.left + 8 if z == 0 else JANELA_P.right - 8 - MH_ZONA_W
    return pygame.Rect(x, JANELA_P.top + 58, MH_ZONA_W, MH_ZONA_H)

def mh_rect_vaga(z, s):
    zona = mh_rect_zona(z)
    return pygame.Rect(zona.left + 6, zona.top + 26 + s * 23, zona.width - 12, 20)

def mh_rect_pilha(i):
    col, lin = i % 4, i // 4
    return pygame.Rect(JANELA_P.left + 8 + col * (MH_CARD_W + 4), JANELA_P.top + 210 + lin * (MH_CARD_H + 4),
                       MH_CARD_W, MH_CARD_H)

def criar_minigame_cofre():
    mg = mg_novo()
    seguros = [m for m in MH_METODOS if m[1]]
    inseguros = [m for m in MH_METODOS if not m[1] and m[0] != "Texto puro"]
    escolhidos = (random.sample(seguros, MH_SEGUROS) + [MH_METODOS[0]]
                  + random.sample(inseguros, MH_INSEGUROS - 1))
    random.shuffle(escolhidos)
    mg["itens"] = [{"nome": n, "seguro": s, "guarda": g, "explica": e, "lugar": None, "pilha": i}
                   for i, (n, s, g, e) in enumerate(escolhidos)]
    mg["arrasto"] = None
    mg["explica"], mg["explica_cor"] = "", BRANCO
    return mg

def atualizar_minigame_cofre(mg, dt):
    mg_passo(mg, dt)

def clicar_minigame_cofre(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    for it in mg["itens"]:
        if it["lugar"] is None:
            r = mh_rect_pilha(it["pilha"])
            if r.collidepoint(cursor):
                mg["arrasto"] = {"item": it, "ox": cursor[0] - r.x, "oy": cursor[1] - r.y}
                break
    return None

def soltar_minigame_cofre(mg, cursor):
    a = mg["arrasto"]
    mg["arrasto"] = None
    if a is None or mg["fase"] != "jogando":
        return None
    it = a["item"]
    for z, (nome_zona, seguro, _) in enumerate(MH_ZONAS):
        if mh_rect_zona(z).collidepoint(cursor):
            if seguro == it["seguro"]:
                vaga = sum(1 for x in mg["itens"] if x["lugar"] and x["lugar"][0] == z)
                it["lugar"] = (z, vaga)
                mg_acerto(mg, f"Correto! {it['nome']} é {'seguro' if seguro else 'inseguro'}. +{MH_PTS}", MH_PTS)
                mg["explica"], mg["explica_cor"] = it["explica"], VERDE
                if all(x["lugar"] for x in mg["itens"]):
                    mg_encerrar(mg, True, "As senhas do cofre estão protegidas!")
            else:
                mg_erro(mg, f"Errado! {it['nome']} {'é seguro' if it['seguro'] else 'não protege as senhas'}. -1 vida",
                        "As senhas do cofre foram expostas!")
                mg["explica"], mg["explica_cor"] = it["explica"], (240, 140, 140)
            break
    return None

# ---------- desenho do minigame do cofre ----------
def mh_cortar(texto, fnt, largura):
    """Corta o texto com '...' até caber na largura."""
    if fnt.size(texto)[0] <= largura:
        return texto
    while texto and fnt.size(texto + "...")[0] > largura:
        texto = texto[:-1]
    return texto + "..."

def mh_desenhar_cartao(surf, it, r, fundo=(70, 76, 98), borda=(140, 150, 170)):
    pygame.draw.rect(surf, fundo, r)
    pygame.draw.rect(surf, borda, r, width=2)
    desenhar_texto(surf, fonte_que_cabe(it["nome"], r.width - 14, fonte_mini, fonte_micro), it["nome"], BRANCO,
                   (r.left + 7, r.top + 5))
    caixa = pygame.Rect(r.left + 5, r.top + 21, r.width - 10, 15)
    pygame.draw.rect(surf, (25, 28, 36), caixa)
    desenhar_texto(surf, fonte_micro, mh_cortar(it["guarda"], fonte_micro, caixa.width - 6),
                   (150, 230, 160), (caixa.left + 3, caixa.centery), "midleft")

def mh_desenhar_cofre(surf, mg):
    c = MH_COFRE
    seguros = [it for it in mg["itens"] if it["seguro"]]
    feitos = sum(1 for it in mg["itens"] if it["lugar"])
    completo = feitos == len(mg["itens"])
    porta = pygame.Rect(c.left + 4, c.top + 18, c.width - 8, 70)
    pygame.draw.rect(surf, (20, 22, 30), porta.move(3, 3))
    pygame.draw.rect(surf, (120, 128, 145), porta)
    pygame.draw.rect(surf, (200, 205, 215), porta, width=2)
    pygame.draw.rect(surf, (90, 96, 112), porta.inflate(-14, -14), width=2)
    centro = porta.center
    ang = mg["relogio"] * 2 if mg["fase"] == "jogando" else 0
    pygame.draw.circle(surf, (60, 64, 76), centro, 15)
    pygame.draw.circle(surf, (210, 215, 225), centro, 15, 2)
    for k in range(3):                                   # manivela do cofre
        a = ang + k * 2.094
        pygame.draw.line(surf, (210, 215, 225), centro,
                         (centro[0] + math.cos(a) * 13, centro[1] + math.sin(a) * 13), 2)
    luz = VERDE if completo else (VERMELHO if int(mg["relogio"] * 3) % 2 == 0 else (120, 40, 40))
    pygame.draw.circle(surf, luz, (porta.right - 9, porta.top + 9), 4)
    desenhar_texto(surf, fonte_mini, "Cofre", (255, 225, 90), (c.centerx, c.top + 8), "center")

    # barra de proteção
    desenhar_texto(surf, fonte_micro, "Proteção", (200, 200, 210), (c.centerx, c.top + 100), "center")
    barra = pygame.Rect(c.left + 6, c.top + 110, c.width - 12, 10)
    pygame.draw.rect(surf, (20, 22, 30), barra)
    frac = feitos / len(mg["itens"])
    pygame.draw.rect(surf, VERDE if completo else (240, 200, 60), (barra.left, barra.top, int(barra.width * frac), barra.height))
    pygame.draw.rect(surf, (200, 205, 215), barra, width=1)
    desenhar_texto(surf, fonte_micro, f"{feitos}/{len(mg['itens'])}", BRANCO, (c.centerx, c.top + 132), "center")

def desenhar_minigame_cofre(surf, cursor, mg):
    n_ok = sum(1 for it in mg["itens"] if it["lugar"])
    mg_desenhar_base(surf, cursor, mg, f"Classificados {n_ok}/{len(mg['itens'])}", MH_VIDAS)
    T = JANELA_P.top
    jogando = mg["fase"] == "jogando"
    arr = mg["arrasto"] if jogando else None

    if not mg_desenhar_msg(surf, mg, T + 34):
        dica = "Arraste cada cartão: SEGURO protege as senhas, INSEGURO deixa elas expostas."
        desenhar_texto(surf, fonte_que_cabe(dica, JANELA_P.width - 20, fonte_micro), dica,
                       (170, 175, 190), (JANELA_P.centerx, T + 46), "center")

    # zonas
    for z, (nome, seguro, cor) in enumerate(MH_ZONAS):
        r = mh_rect_zona(z)
        hover = arr is not None and r.collidepoint(cursor)
        pygame.draw.rect(surf, (58, 78, 108) if hover else (36, 40, 54), r)
        pygame.draw.rect(surf, cor, r, width=3 if hover else 2)
        desenhar_texto(surf, fonte_que_cabe(nome, r.width - 16, fonte_mini, fonte_micro), nome, cor,
                       (r.centerx, r.top + 12), "center")
        for s in range(MH_INSEGUROS if z == 0 else MH_SEGUROS):
            pygame.draw.rect(surf, (52, 57, 76), mh_rect_vaga(z, s), width=1)
    for it in mg["itens"]:
        if it["lugar"]:
            z, s = it["lugar"]
            v = mh_rect_vaga(z, s)
            cor = MH_ZONAS[z][2]
            pygame.draw.rect(surf, (40, 100, 60) if z == 1 else (110, 45, 45), v)
            pygame.draw.rect(surf, cor, v, width=2)
            desenhar_texto(surf, fonte_que_cabe(it["nome"], v.width - 8, fonte_mini, fonte_micro), it["nome"],
                           BRANCO, v.center, "center")

    mh_desenhar_cofre(surf, mg)

    # pilha de cartões
    for i in range(len(mg["itens"])):
        pygame.draw.rect(surf, (48, 53, 70), mh_rect_pilha(i), width=1)
    for it in mg["itens"]:
        if it["lugar"] is None and not (arr and arr["item"] is it):
            r = mh_rect_pilha(it["pilha"])
            quente = jogando and arr is None and r.collidepoint(cursor)
            mh_desenhar_cartao(surf, it, r, COR_HOVER if quente else (70, 76, 98))

    # explicação do último cartão
    caixa = pygame.Rect(JANELA_P.left + 8, T + 300, JANELA_P.width - 16, 28)
    pygame.draw.rect(surf, (25, 28, 36), caixa)
    pygame.draw.rect(surf, COR_BORDA, caixa, width=1)
    if mg["explica"]:
        desenhar_texto(surf, fonte_que_cabe(mg["explica"], caixa.width - 16, fonte_mini, fonte_micro),
                       mg["explica"], mg["explica_cor"], caixa.center, "center")
    else:
        desenhar_texto(surf, fonte_micro, "A caixinha verde mostra como a senha \"mel123\" fica gravada no banco.",
                       (170, 175, 190), caixa.center, "center")

    # cartão sendo arrastado
    if arr:
        r = pygame.Rect(cursor[0] - arr["ox"], cursor[1] - arr["oy"], MH_CARD_W, MH_CARD_H)
        pygame.draw.rect(surf, (20, 22, 30), r.move(4, 4))
        mh_desenhar_cartao(surf, arr["item"], r, (95, 110, 150), BRANCO)

    mg_desenhar_flash(surf, mg)
    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Cofre secreto", [
            "O cofre da colmeia guarda senhas que precisam ser protegidas. Cada cartão é um jeito de armazenar a senha.",
            "Arraste cada cartão para ARMAZENAMENTO SEGURO ou ARMAZENAMENTO INSEGURO. Nenhuma senha pode ficar em texto puro!",
            f"1 minuto e {MH_VIDAS} vidas. Categoria errada = -1 vida. Fechar (X) = desistir (50%)."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Cofre protegido!", "Senhas expostas!")
# ======================================================================
# fim do minigame 9
# ======================================================================

# ======================================================================
# MINIGAME 10: REORGANIZANDO A COLMEIA (Arquitetura modular)
# A colmeia foi construída bagunçada: tudo depende de tudo.
# Etapa 1: o jogador arrasta cada setor para o grupo da sua responsabilidade
#          (as dependências bagunçadas vão sumindo).
# Etapa 2: os grupos viram módulos e o jogador conecta SÓ os módulos que
#          precisam trocar informações (conexão desnecessária = -1 vida).
# ======================================================================
MO_TEMPO = 90.0            # este minigame tem duas etapas, então ganha 1min30
MO_VIDAS = 3
MO_PTS = 10
MO_BAGUNCA = 16            # quantas dependências bagunçadas aparecem no começo
MO_REQ = 3                 # quantas conexões são realmente necessárias
# (nome do grupo, cor, setores)
MO_GRUPOS = [("Produção", (250, 200, 60), ["Coleta de néctar", "Fábrica de mel", "Estoque de mel"]),
             ("Cuidado", (240, 140, 190), ["Berçário", "Alimentar larvas", "Cuidar da rainha"]),
             ("Segurança", (235, 90, 90), ["Guarda da entrada", "Alarme", "Patrulha"]),
             ("Comunicação", (110, 180, 240), ["Mensageiras", "Mapa das flores", "Dança das abelhas"])]
# (par de grupos, motivo) - a partida sorteia MO_REQ destas como necessárias
MO_NECESSIDADES = [((0, 1), "Alimentar larvas precisa do mel do Estoque de mel."),
                   ((1, 2), "O Alarme precisa avisar quem vai Cuidar da rainha."),
                   ((0, 3), "O Mapa das flores guia a Coleta de néctar."),
                   ((2, 3), "A Guarda da entrada manda alertas pelas Mensageiras."),
                   ((0, 2), "A Patrulha protege o Estoque de mel."),
                   ((1, 3), "O Berçário avisa as Mensageiras quando nascem abelhas.")]
MO_ZONA_W, MO_ZONA_H = 138, 112
MO_BLOCO_W, MO_BLOCO_H = 138, 28
MO_MOD_W, MO_MOD_H = 180, 78
MO_MOD_POS = [(JANELA_P.left + 110, JANELA_P.top + 104), (JANELA_P.right - 110, JANELA_P.top + 104),
              (JANELA_P.left + 110, JANELA_P.top + 204), (JANELA_P.right - 110, JANELA_P.top + 204)]

def mo_rect_zona(z):
    return pygame.Rect(JANELA_P.left + 8 + z * (MO_ZONA_W + 4), JANELA_P.top + 58, MO_ZONA_W, MO_ZONA_H)

def mo_rect_vaga(z, s):
    zona = mo_rect_zona(z)
    return pygame.Rect(zona.left + 5, zona.top + 24 + s * 28, zona.width - 10, 24)

def mo_rect_pilha(i):
    col, lin = i % 4, i // 4
    return pygame.Rect(JANELA_P.left + 8 + col * (MO_BLOCO_W + 4), JANELA_P.top + 182 + lin * 32,
                       MO_BLOCO_W, MO_BLOCO_H)

def mo_rect_bloco(b):
    return mo_rect_vaga(*b["lugar"]) if b["lugar"] else mo_rect_pilha(b["pilha"])

def mo_rect_modulo(g):
    r = pygame.Rect(0, 0, MO_MOD_W, MO_MOD_H)
    r.center = MO_MOD_POS[g]
    return r

def mo_modulo_em(cursor):
    for g in range(len(MO_GRUPOS)):
        if mo_rect_modulo(g).inflate(8, 8).collidepoint(cursor):
            return g
    return None

def criar_minigame_modular():
    mg = mg_novo(tempo=MO_TEMPO)
    blocos = [{"nome": nome, "grupo": g, "lugar": None, "pilha": 0}
              for g, (_, _, setores) in enumerate(MO_GRUPOS) for nome in setores]
    random.shuffle(blocos)
    for i, b in enumerate(blocos):
        b["pilha"] = i
    mg["blocos"] = blocos
    # dependências bagunçadas: ligações entre setores de grupos diferentes
    pares = [(a, b) for a in range(len(blocos)) for b in range(a + 1, len(blocos))
             if blocos[a]["grupo"] != blocos[b]["grupo"]]
    mg["bagunca"] = random.sample(pares, MO_BAGUNCA)
    mg["etapa"] = 1
    mg["arrasto"] = None
    mg["necessarias"] = random.sample(MO_NECESSIDADES, MO_REQ)
    mg["links"] = set()
    return mg

def atualizar_minigame_modular(mg, dt):
    mg_passo(mg, dt)

def clicar_minigame_modular(mg, cursor):
    tratado, pts = mg_clique_base(mg, cursor)
    if tratado:
        return pts
    if mg["etapa"] == 1:
        for b in mg["blocos"]:
            if b["lugar"] is None:
                r = mo_rect_pilha(b["pilha"])
                if r.collidepoint(cursor):
                    mg["arrasto"] = {"bloco": b, "ox": cursor[0] - r.x, "oy": cursor[1] - r.y}
                    break
    else:
        g = mo_modulo_em(cursor)
        if g is not None:
            mg["arrasto"] = {"origem": g}
    return None

def mo_conectar(mg, a, b):
    par = (min(a, b), max(a, b))
    nomes = f"{MO_GRUPOS[a][0]} e {MO_GRUPOS[b][0]}"
    pares_necessarios = [p for p, _ in mg["necessarias"]]
    if par in mg["links"]:
        mg_msg(mg, "Essa conexão já existe.", (200, 200, 210), 1.2)
    elif par in pares_necessarios:
        mg["links"].add(par)
        mg_acerto(mg, f"{nomes} conectados: conexão necessária! +{MO_PTS}", MO_PTS)
        if len(mg["links"]) >= len(pares_necessarios):
            mg_encerrar(mg, True, "Colmeia modular e com poucas dependências!", 1.2)
    else:
        mg_erro(mg, f"Dependência desnecessária! {nomes} não precisam se falar. -1 vida",
                "A colmeia ficou cheia de dependências!")

def soltar_minigame_modular(mg, cursor):
    a = mg["arrasto"]
    mg["arrasto"] = None
    if a is None or mg["fase"] != "jogando":
        return None
    if mg["etapa"] == 1:
        b = a["bloco"]
        for z, (nome, _, _) in enumerate(MO_GRUPOS):
            if mo_rect_zona(z).collidepoint(cursor):
                if z == b["grupo"]:
                    vaga = sum(1 for x in mg["blocos"] if x["lugar"] and x["lugar"][0] == z)
                    b["lugar"] = (z, vaga)
                    if all(x["lugar"] for x in mg["blocos"]):
                        mg["etapa"] = 2
                        mg["pontos"] += MO_PTS
                        mg_msg(mg, "Setores organizados! Agora conecte só o necessário.", VERDE, 2.5)
                    else:
                        mg_acerto(mg, f"{b['nome']} faz parte de {nome}! +{MO_PTS}", MO_PTS)
                else:
                    mg_erro(mg, f"{b['nome']} não é responsabilidade de {nome}! -1 vida",
                            "A colmeia continua bagunçada!")
                break
    else:
        destino = mo_modulo_em(cursor)
        if destino is not None and destino != a["origem"]:
            mo_conectar(mg, a["origem"], destino)
    return None

# ---------- desenho do minigame da arquitetura modular ----------
def mo_desenhar_bloco(surf, b, r, fundo=(70, 76, 98), borda=(140, 150, 170)):
    pygame.draw.rect(surf, fundo, r)
    pygame.draw.rect(surf, borda, r, width=2)
    desenhar_texto(surf, fonte_que_cabe(b["nome"], r.width - 10, fonte_mini, fonte_micro), b["nome"],
                   BRANCO, r.center, "center")

def mo_desenhar_etapa1(surf, cursor, mg):
    T = JANELA_P.top
    jogando = mg["fase"] == "jogando"
    arr = mg["arrasto"] if jogando else None

    # grupos
    for z, (nome, cor, setores) in enumerate(MO_GRUPOS):
        r = mo_rect_zona(z)
        hover = arr is not None and r.collidepoint(cursor)
        pygame.draw.rect(surf, (58, 78, 108) if hover else (36, 40, 54), r)
        pygame.draw.rect(surf, cor, r, width=3 if hover else 2)
        desenhar_texto(surf, fonte_mini, nome, cor, (r.centerx, r.top + 11), "center")
        for s in range(len(setores)):
            pygame.draw.rect(surf, (52, 57, 76), mo_rect_vaga(z, s), width=1)

    # dependências bagunçadas (somem quando os dois setores já estão organizados)
    restantes = 0
    for i, j in mg["bagunca"]:
        bi, bj = mg["blocos"][i], mg["blocos"][j]
        if bi["lugar"] and bj["lugar"]:
            continue
        restantes += 1
        pygame.draw.line(surf, (150, 60, 70), mo_rect_bloco(bi).center, mo_rect_bloco(bj).center, 1)

    # setores
    for i in range(len(mg["blocos"])):
        pygame.draw.rect(surf, (48, 53, 70), mo_rect_pilha(i), width=1)
    for b in mg["blocos"]:
        if arr and arr["bloco"] is b:
            continue
        r = mo_rect_bloco(b)
        if b["lugar"]:
            cor = MO_GRUPOS[b["lugar"][0]][1]
            mo_desenhar_bloco(surf, b, r, (52, 60, 80), cor)
        else:
            quente = jogando and arr is None and r.collidepoint(cursor)
            mo_desenhar_bloco(surf, b, r, COR_HOVER if quente else (70, 76, 98))

    # contador de bagunça
    caixa = pygame.Rect(JANELA_P.left + 8, T + 304, JANELA_P.width - 16, 24)
    pygame.draw.rect(surf, (25, 28, 36), caixa)
    pygame.draw.rect(surf, COR_BORDA, caixa, width=1)
    desenhar_texto(surf, fonte_mini, f"Dependências bagunçadas: {restantes}",
                   (240, 140, 140) if restantes else VERDE, caixa.center, "center")

    if arr:
        r = pygame.Rect(cursor[0] - arr["ox"], cursor[1] - arr["oy"], MO_BLOCO_W, MO_BLOCO_H)
        pygame.draw.rect(surf, (20, 22, 30), r.move(4, 4))
        mo_desenhar_bloco(surf, arr["bloco"], r, (95, 110, 150), BRANCO)

def mo_desenhar_etapa2(surf, cursor, mg):
    T = JANELA_P.top
    jogando = mg["fase"] == "jogando"
    arr = mg["arrasto"] if jogando else None

    # conexões feitas (por baixo dos módulos)
    for (a, b) in mg["links"]:
        pygame.draw.line(surf, (255, 215, 90), MO_MOD_POS[a], MO_MOD_POS[b], 6)
        pygame.draw.line(surf, (255, 245, 170), MO_MOD_POS[a], MO_MOD_POS[b], 2)

    # linha sendo arrastada (por baixo dos módulos)
    if arr:
        pygame.draw.line(surf, BRANCO, MO_MOD_POS[arr["origem"]], cursor, 3)

    # módulos
    alvo = mo_modulo_em(cursor) if arr else None
    for g, (nome, cor, setores) in enumerate(MO_GRUPOS):
        r = mo_rect_modulo(g)
        destaque = g == alvo or (arr and arr["origem"] == g) or (jogando and arr is None and r.collidepoint(cursor))
        pygame.draw.rect(surf, (20, 22, 30), r.move(4, 4))
        pygame.draw.rect(surf, (58, 66, 90) if destaque else (40, 45, 60), r)
        pygame.draw.rect(surf, BRANCO if destaque else cor, r, width=3 if destaque else 2)
        cab = pygame.Rect(r.left, r.top, r.width, 20)
        pygame.draw.rect(surf, cor, cab)
        desenhar_texto(surf, fonte_mini, f"Módulo {nome}", (30, 25, 20), cab.center, "center")
        for k, setor in enumerate(setores):
            desenhar_texto(surf, fonte_micro, setor, (210, 215, 225), (r.left + 10, r.top + 30 + k * 15), "midleft")

    # lista do que precisa trocar informações
    desenhar_texto(surf, fonte_micro, "Só estas trocas de informação são necessárias:", (255, 225, 90),
                   (JANELA_P.left + 10, T + 258), "midleft")
    for k, (par, motivo) in enumerate(mg["necessarias"]):
        rr = pygame.Rect(JANELA_P.left + 8, T + 268 + k * 22, JANELA_P.width - 16, 20)
        feita = par in mg["links"]
        pygame.draw.rect(surf, (40, 100, 60) if feita else (36, 40, 54), rr)
        pygame.draw.rect(surf, VERDE if feita else (90, 100, 120), rr, width=1)
        desenhar_texto(surf, fonte_que_cabe(motivo, rr.width - 40, fonte_mini, fonte_micro), motivo,
                       BRANCO, (rr.left + 8, rr.centery), "midleft")
        if feita:
            desenhar_check(surf, pygame.Rect(rr.right - 26, rr.centery - 11, 22, 22))

def desenhar_minigame_modular(surf, cursor, mg):
    if mg["etapa"] == 1:
        rotulo = f"Etapa 1: setores {sum(1 for b in mg['blocos'] if b['lugar'])}/{len(mg['blocos'])}"
    else:
        rotulo = f"Etapa 2: conexões {len(mg['links'])}/{len(mg['necessarias'])}"
    mg_desenhar_base(surf, cursor, mg, rotulo, MO_VIDAS)
    T = JANELA_P.top

    if not mg_desenhar_msg(surf, mg, T + 34):
        if mg["etapa"] == 1:
            dica = "Arraste cada setor para o grupo da sua responsabilidade."
        else:
            dica = "Arraste de um módulo a outro para conectar. Conecte só o que a lista pede."
        desenhar_texto(surf, fonte_que_cabe(dica, JANELA_P.width - 20, fonte_micro), dica,
                       (170, 175, 190), (JANELA_P.centerx, T + 46), "center")

    if mg["etapa"] == 1:
        mo_desenhar_etapa1(surf, cursor, mg)
    else:
        mo_desenhar_etapa2(surf, cursor, mg)

    mg_desenhar_flash(surf, mg)
    if mg["fase"] == "intro":
        mg_desenhar_intro(surf, cursor, "Reorganizando a colmeia", [
            "A colmeia foi construída bagunçada: todos os setores dependem uns dos outros e qualquer problema derruba tudo.",
            "1) Arraste cada setor para o grupo da sua responsabilidade. 2) Depois, conecte só os módulos que precisam trocar informações.",
            f"1min30 e {MO_VIDAS} vidas. Grupo errado ou conexão desnecessária = -1 vida. Fechar (X) = desistir (50%)."])
    elif mg["fase"] == "fim":
        mg_desenhar_fim(surf, cursor, mg, "Colmeia modular!", "Colmeia desorganizada!")
# ======================================================================
# fim do minigame 10
# ======================================================================

# minigames de verdade já prontos: número do desafio -> funções do minigame
MINIGAMES = {
    1: {"criar": criar_minigame_colmeia, "atualizar": atualizar_minigame_colmeia,
        "clicar": clicar_minigame_colmeia, "desenhar": desenhar_minigame_colmeia},
    2: {"criar": criar_minigame_polen, "atualizar": atualizar_minigame_polen,
        "clicar": clicar_minigame_polen, "desenhar": desenhar_minigame_polen},
    3: {"criar": criar_minigame_cache, "atualizar": atualizar_minigame_cache,
        "clicar": clicar_minigame_cache, "soltar": soltar_minigame_cache,
        "desenhar": desenhar_minigame_cache},
    4: {"criar": criar_minigame_regressao, "atualizar": atualizar_minigame_regressao,
        "clicar": clicar_minigame_regressao, "desenhar": desenhar_minigame_regressao},
    5: {"criar": criar_minigame_api, "atualizar": atualizar_minigame_api,
        "clicar": clicar_minigame_api, "soltar": soltar_minigame_api,
        "desenhar": desenhar_minigame_api},
    6: {"criar": criar_minigame_fluxo, "atualizar": atualizar_minigame_fluxo,
        "clicar": clicar_minigame_fluxo, "soltar": soltar_minigame_fluxo,
        "desenhar": desenhar_minigame_fluxo},
    7: {"criar": criar_minigame_atomicidade, "atualizar": atualizar_minigame_atomicidade,
        "clicar": clicar_minigame_atomicidade, "desenhar": desenhar_minigame_atomicidade},
    8: {"criar": criar_minigame_circuito, "atualizar": atualizar_minigame_circuito,
        "clicar": clicar_minigame_circuito, "desenhar": desenhar_minigame_circuito},
    9: {"criar": criar_minigame_cofre, "atualizar": atualizar_minigame_cofre,
        "clicar": clicar_minigame_cofre, "soltar": soltar_minigame_cofre,
        "desenhar": desenhar_minigame_cofre},
    10: {"criar": criar_minigame_modular, "atualizar": atualizar_minigame_modular,
         "clicar": clicar_minigame_modular, "soltar": soltar_minigame_modular,
         "desenhar": desenhar_minigame_modular},
}
# Minigames com "soltar" usam arrastar e soltar (o jogo chama essa função quando o botão do mouse é solto).

# ---------- HUD fora da tela do computador (tempo, energia e moedas) ----------
def desenhar_hud(surf, minutos, energia, moedas):
    # canto superior esquerdo: horário e barra de energia
    p = PAINEL_TEMPO
    desenhar_painel(surf, p)
    surf.blit(icone_relogio, (p.left + 14, p.top + 10))
    desenhar_texto(surf, fonte_hud, hora_atual(minutos), BRANCO,
                   (p.left + 14 + icone_relogio.get_width() + 12,
                    p.top + 10 + icone_relogio.get_height() // 2), "midleft")

    surf.blit(icone_raio, (p.left + 17, p.top + 47))
    barra = pygame.Rect(p.left + 46, p.top + 50, 100, 18)
    pygame.draw.rect(surf, (15, 18, 24), barra)
    largura = int(barra.width * min(energia, 100) / 100)   # barra cheia em 100%
    if largura > 0:
        pygame.draw.rect(surf, (70, 200, 90), (barra.left, barra.top, largura, barra.height))
        pygame.draw.rect(surf, (140, 240, 150), (barra.left, barra.top, largura, 3))
    cor_borda = (255, 215, 90) if energia > 100 else (200, 205, 215)  # dourada acima de 100%
    pygame.draw.rect(surf, cor_borda, barra, width=2)
    desenhar_texto(surf, fonte_hud_peq, f"{fmt_pct(energia)}%", BRANCO,
                   (barra.right + 10, barra.centery), "midleft")

    # canto superior direito: moedas
    c = PAINEL_MOEDAS
    desenhar_painel(surf, c)
    surf.blit(icone_moeda, (c.left + 12, c.centery - icone_moeda.get_height() // 2))
    desenhar_texto(surf, fonte_hud, str(moedas), (255, 225, 90), (c.right - 14, c.centery), "midright")

# ---------- Aviso de troca de dia / fim do jogo (tela escura) ----------
COBERTURA = pygame.Surface((LARGURA, ALTURA))
COBERTURA.fill((0, 0, 0))

def desenhar_aviso(surf, aviso, decorrido):
    alpha = min(200, int(200 * decorrido / 500))   # escurece aos poucos
    COBERTURA.set_alpha(alpha)
    surf.blit(COBERTURA, (0, 0))
    if alpha < 200:
        return
    cx = LARGURA // 2
    y = ALTURA // 2 - 80
    desenhar_texto(surf, fonte_hud, aviso["titulo"], (255, 225, 90), (cx, y), "center")
    y += 60
    for linha in aviso["linhas"]:
        desenhar_texto(surf, fonte_titulo, linha, BRANCO, (cx, y), "center")
        y += 40
    desenhar_texto(surf, fonte, aviso["rodape"], (170, 175, 190), (cx, y + 24), "center")

# ---------- Estado do jogo ----------
estado = "jogando"        # "jogando" | "aviso" (troca de dia) | "fim" (acabou o jogo)
aviso = None
aviso_inicio = 0
tela = "inicio"           # "inicio" | "pergunta" | "minigame"
lista_aberta = False
detalhe_idx = None        # índice do desafio cuja descrição está aberta
desafio_atual = None      # desafio escolhido no botão Selecionar
pergunta_layout = None
erradas = set()           # alternativas já erradas neste desafio
acertou = False
escolhida = None
minigame = None           # partida do minigame em andamento (None = minigame provisório)
minigame_api = None       # funções do minigame em andamento (criar/atualizar/clicar/desenhar)
dia = 1
minutos = 0               # minutos trabalhados no dia: 0 = 08:00 | 240 = 12:00 | 480 = 17:00
energia = ENERGIA_DIA1
cafes_dia = 0
cafe_popup_ate = 0        # até quando o café aparece na tela
cafe_popup_pct = 0
toast_texto = ""          # aviso curto no topo da tela (vermelho = erro, verde = compra/almoço)
toast_ate = 0
toast_verde = False
shop_aberta = False       # janela da loja aberta
shop_item = None          # índice do item da loja com os detalhes abertos

def mostrar_toast(texto, verde=False, duracao=4000):
    global toast_texto, toast_ate, toast_verde
    toast_texto, toast_verde = texto, verde
    toast_ate = pygame.time.get_ticks() + duracao

def comprar_item(item):
    """Compra o item: aplica o efeito e desconta as moedas (se puder comprar)."""
    global energia, moedas_gastas
    motivo = motivo_nao_compra(item, moedas_disponiveis(), energia)
    if motivo:
        mostrar_toast(motivo, verde=False, duracao=2500)
        return
    if item["id"] == "energetico":
        energia = min(ENERGIA_MAX, energia + ENERGETICO_PCT)   # consumível: usa na hora
    else:
        compras[item["id"]] = True                             # permanente
    moedas_gastas += item["preco"]
    mostrar_toast(item["comprado"], verde=True)

def finalizar_desafio(ganho):
    """Gasta tempo e energia do desafio. ganho: 10 (pergunta + minigame concluído), 5 (só a pergunta)
    ou 0 (errou a pergunta). Se o dia acabou, troca de dia."""
    global minutos, energia, cafes_dia, dia, estado, aviso, aviso_inicio
    global tela, lista_aberta, detalhe_idx, cafe_popup_ate, cafe_popup_pct
    global toast_texto, toast_ate, toast_verde, minigame, minigame_api

    d = desafio_atual
    if ganho > 0:
        d["pontos"] = max(d["pontos"], ganho)      # nunca ganha pontos em duplicidade

    almoco = ALMOCO_PCT if compras["mes"] else 0   # compra do mês: energia ao passar das 12h
    minutos, energia, cafes_dia, cafes_novos, fim_do_dia, ganhou_almoco = calcular_escolha(
        minutos, energia, cafes_dia, d["tempo_h"], d["energia"], almoco)

    tela = "inicio"
    minigame = None
    minigame_api = None
    lista_aberta = ganho == 0                      # se errou, volta direto para a lista
    detalhe_idx = None
    agora = pygame.time.get_ticks()

    if ganho == 0:
        toast_texto = f"Errou! -{formatar_duracao(d['tempo_h'])} e -{d['energia']}% de energia"
        toast_ate = agora + 4000
        toast_verde = False
    elif ganhou_almoco:
        toast_texto = f"Almoço da compra do mês: +{ALMOCO_PCT}% de energia!"
        toast_ate = agora + 4000
        toast_verde = True

    todos_resolvidos = all(x["pontos"] >= PONTOS_DESAFIO for x in DESAFIOS)
    sem_opcoes = not any(x["pontos"] < PONTOS_DESAFIO and pode_fazer(x, minutos, energia)
                         for x in DESAFIOS)
    fim_do_dia = fim_do_dia or sem_opcoes          # nada mais cabe: o dia acaba

    if (fim_do_dia and dia >= DIAS_TOTAIS) or todos_resolvidos:
        # a pontuação total é escondida: o jogador só vê se venceu ou perdeu
        venceu = round(pontuacao_total(), 6) >= PONTUACAO_VITORIA
        estado = "fim"
        aviso = {"titulo": "Fim do jogo",
                 "linhas": ["Vitória! Os bugs foram contidos." if venceu
                            else "Derrota: ainda restavam bugs no sistema."],
                 "rodape": "R = jogar de novo  |  M = tela inicial"}
        aviso_inicio = agora
        cafe_popup_ate = 0
        toast_ate = 0
    elif fim_do_dia:
        dia_que_acabou = dia
        dia += 1
        energia = energia_novo_dia(energia)        # dorme (+100%, máx. 150%) e perde 20% no deslocamento
        minutos = 0
        cafes_dia = 0
        faltam = DIAS_TOTAIS - dia_que_acabou
        texto_faltam = "Falta 1 dia" if faltam == 1 else f"Faltam {faltam} dias"
        estado = "aviso"
        aviso = {"titulo": f"Fim do dia {dia_que_acabou}",
                 "linhas": [texto_faltam, f"Dia {dia} começa com {fmt_pct(energia)}% de energia"],
                 "rodape": "Clique para continuar"}
        aviso_inicio = agora
        cafe_popup_ate = 0
        toast_ate = 0
    elif cafes_novos > 0:
        cafe_popup_pct = cafes_novos * CAFE_PCT
        cafe_popup_ate = agora + 4000

def reiniciar_jogo():
    """Recomeça do zero: dia 1, 08:00, 100% de energia, sem pontos, sem moedas e sem compras."""
    global estado, aviso, tela, minigame, minigame_api, lista_aberta, detalhe_idx
    global dia, minutos, energia, cafes_dia, cafe_popup_ate, toast_ate
    global shop_aberta, shop_item, moedas_gastas, pausado
    estado = "jogando"
    aviso = None
    tela = "inicio"
    minigame = None
    minigame_api = None
    lista_aberta = False
    detalhe_idx = None
    dia = 1
    minutos = 0
    energia = ENERGIA_DIA1
    cafes_dia = 0
    cafe_popup_ate = 0
    toast_ate = 0
    shop_aberta = False
    shop_item = None
    moedas_gastas = 0
    pausado = False
    for chave in compras:
        compras[chave] = False
    for d in DESAFIOS:
        d["pontos"] = 0

# ======================================================================
# TELA INICIAL, OPÇÕES, MÚSICA, HISTÓRIA E PAUSE
# ======================================================================
modo = "menu"             # "menu" (tela inicial) | "historia" (chefe explicando) | "jogo"
opcoes_abertas = False    # janela de opções da tela inicial
arrastando_volume = False
pausado = False
hist_pag = 0              # página da história
hist_chars = 0.0          # quantas letras da página já apareceram (efeito de digitação)

# ---------- Música de fundo ----------
# Se você colocar na pasta do jogo um arquivo chamado musica.mp3, musica.ogg ou musica.wav,
# ele toca no lugar da música gerada pelo código.
ARQUIVO_MUSICA_GERADA = "musica_beesiness.wav"   # criada na primeira vez que o jogo abre
som_ligado = True
volume = 0.5              # 0.0 a 1.0
audio_ok = False

MUSICA_BPM = 108
# melodia: cada item é uma colcheia; "-" continua a nota anterior; "|" separa os compassos
MUSICA_MELODIA = ("E5 - G5 - E5 D5 C5 - | C5 - E5 - A5 - G5 - | A5 - G5 F5 E5 - C5 - | D5 - G4 - B4 - D5 - | "
                  "E5 G5 C6 - B5 - G5 - | A5 - E5 - C5 - E5 - | F5 - A5 - G5 F5 E5 D5 | D5 - B4 - G4 - - -")
# (baixo, notas do acorde) de cada compasso: C, Am, F, G (duas vezes)
MUSICA_ACORDES = [("C3", ["C4", "E4", "G4"]), ("A2", ["A3", "C4", "E4"]),
                  ("F2", ["F3", "A3", "C4"]), ("G2", ["G3", "B3", "D4"])] * 2

def freq_nota(nota):
    """'A4' -> 440 Hz"""
    semitom = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[nota[0]]
    midi = 12 * (int(nota[-1]) + 1) + semitom
    return 440.0 * 2 ** ((midi - 69) / 12)

def gerar_musica_wav(destino):
    """Cria uma musiquinha chiptune (melodia + arpejo + baixo) e salva em WAV."""
    import array
    import wave
    taxa = 22050
    colcheia = 60 / MUSICA_BPM / 2
    fichas = [f for f in MUSICA_MELODIA.split() if f != "|"]
    total = int(len(fichas) * colcheia * taxa)
    mix = [0.0] * total

    def tocar(inicio, dur, freq, amp, forma):
        i0 = int(inicio * taxa)
        n = min(int(dur * taxa), total - i0)
        periodo = taxa / freq
        ataque = max(1, int(0.004 * taxa))
        for i in range(n):
            fase = (i % periodo) / periodo
            if forma == "pulso":
                v = 1.0 if fase < 0.25 else -1.0
            else:                                   # triangular (mais suave)
                v = 4 * abs(fase - 0.5) - 1
            env = min(1.0, i / ataque) * (1 - i / n)
            mix[i0 + i] += v * amp * env

    # melodia
    i = 0
    while i < len(fichas):
        j = i + 1
        while j < len(fichas) and fichas[j] == "-":
            j += 1
        if fichas[i] != "-":
            tocar(i * colcheia, (j - i) * colcheia * 0.95, freq_nota(fichas[i]), 0.10, "pulso")
        i = j
    # baixo (semínimas) e arpejo (colcheias)
    for c, (baixo, acorde) in enumerate(MUSICA_ACORDES):
        inicio_c = c * 8 * colcheia
        for k in range(4):
            tocar(inicio_c + k * 2 * colcheia, 2 * colcheia * 0.9, freq_nota(baixo), 0.22, "triangulo")
        for k, idx in enumerate([0, 1, 2, 1, 0, 1, 2, 1]):
            tocar(inicio_c + k * colcheia, colcheia * 0.8, freq_nota(acorde[idx]), 0.035, "pulso")

    dados = array.array("h", (int(max(-1.0, min(1.0, v)) * 26000) for v in mix))
    with wave.open(destino, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(dados.tobytes())

def aplicar_volume():
    if audio_ok:
        pygame.mixer.music.set_volume(volume if som_ligado else 0.0)

def iniciar_musica():
    global audio_ok
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
    except pygame.error as e:
        print("Sem áudio disponível:", e)
        return
    propria = None
    for nome in os.listdir(PASTA):
        n = nome.lower()
        if n.startswith("musica.") and n.endswith((".mp3", ".ogg", ".wav")):
            propria = os.path.join(PASTA, nome)
    try:
        if propria:
            pygame.mixer.music.load(propria)
        else:
            caminho = os.path.join(PASTA, ARQUIVO_MUSICA_GERADA)
            if not os.path.exists(caminho):
                janela.fill((40, 26, 12))
                desenhar_texto(janela, fonte_titulo, "Carregando...", (250, 205, 60),
                               (LARGURA // 2, ALTURA // 2), "center")
                pygame.display.flip()
                try:
                    gerar_musica_wav(caminho)
                except OSError:                     # pasta sem permissão: gera só na memória
                    import io
                    caminho = io.BytesIO()
                    gerar_musica_wav(caminho)
                    caminho.seek(0)
            pygame.mixer.music.load(caminho)
        pygame.mixer.music.play(-1)
        audio_ok = True
        aplicar_volume()
    except (pygame.error, OSError) as e:
        print("Não foi possível tocar a música:", e)

# ---------- Abelhas de terno (mascote e chefe) ----------
def criar_abelha_terno(terno, gravata, velha=False, escala=4):
    """Abelha de terno e gravata em pixel art (desenhada em 32x38 e ampliada)."""
    m = pygame.Surface((32, 38), pygame.SRCALPHA)
    preto = (30, 25, 20)
    escuro = tuple(max(0, c - 40) for c in terno)
    amarelo = (235, 190, 70) if velha else (250, 200, 50)
    # asas
    for ax in (1, 20):
        pygame.draw.ellipse(m, (205, 232, 255), (ax, 14, 11, 9))
        pygame.draw.ellipse(m, (150, 190, 230), (ax, 14, 11, 9), 1)
    # pernas
    pygame.draw.rect(m, preto, (12, 34, 3, 3))
    pygame.draw.rect(m, preto, (17, 34, 3, 3))
    # corpo com o terno
    pygame.draw.ellipse(m, terno, (8, 18, 16, 18))
    pygame.draw.ellipse(m, escuro, (8, 18, 16, 18), 1)
    # mãos
    pygame.draw.rect(m, amarelo, (7, 27, 3, 3))
    pygame.draw.rect(m, amarelo, (22, 27, 3, 3))
    # camisa, lapelas, gravata e botões
    pygame.draw.polygon(m, (245, 245, 250), [(12, 19), (20, 19), (16, 28)])
    pygame.draw.line(m, escuro, (12, 19), (15, 27))
    pygame.draw.line(m, escuro, (20, 19), (17, 27))
    pygame.draw.rect(m, gravata, (15, 19, 2, 2))
    pygame.draw.polygon(m, gravata, [(15, 21), (16, 21), (18, 27), (16, 29), (14, 27)])
    m.set_at((16, 31), escuro)
    m.set_at((16, 33), escuro)
    # cabeça e antenas
    pygame.draw.line(m, preto, (13, 6), (10, 1))
    pygame.draw.line(m, preto, (19, 6), (22, 1))
    pygame.draw.rect(m, preto, (9, 0, 2, 2))
    pygame.draw.rect(m, preto, (22, 0, 2, 2))
    pygame.draw.ellipse(m, amarelo, (8, 4, 16, 15))
    pygame.draw.ellipse(m, (130, 80, 20), (8, 4, 16, 15), 1)
    # olhos
    pygame.draw.rect(m, preto, (12, 9, 2, 3))
    pygame.draw.rect(m, preto, (18, 9, 2, 3))
    m.set_at((12, 9), (255, 255, 255))
    m.set_at((18, 9), (255, 255, 255))
    if velha:
        branco = (240, 240, 240)
        pygame.draw.circle(m, (60, 60, 70), (13, 10), 3, 1)       # óculos
        pygame.draw.circle(m, (60, 60, 70), (19, 10), 3, 1)
        pygame.draw.line(m, (60, 60, 70), (15, 10), (17, 10))
        pygame.draw.line(m, branco, (11, 6), (14, 6))             # sobrancelhas
        pygame.draw.line(m, branco, (18, 6), (21, 6))
        pygame.draw.rect(m, branco, (13, 14, 6, 2))               # bigode
        m.set_at((12, 15), branco)
        m.set_at((19, 15), branco)
        for p in ((15, 4), (16, 3), (17, 4)):                     # topete branco
            m.set_at(p, branco)
    else:
        for p in ((14, 14), (15, 15), (16, 15), (17, 14)):        # sorriso
            m.set_at(p, preto)
        m.set_at((11, 13), (240, 140, 120))                       # bochechas
        m.set_at((21, 13), (240, 140, 120))
    return pygame.transform.scale(m, (32 * escala, 38 * escala))

img_mascote = criar_abelha_terno((120, 72, 36), (220, 40, 40), escala=4)
img_chefe = criar_abelha_terno((80, 80, 95), (170, 40, 50), velha=True, escala=4)

# ---------- Tela inicial ----------
def criar_fundo_favos():
    """Favos de mel em tons de amarelo e marrom (pixel art: desenhado pequeno e ampliado 4x)."""
    m = pygame.Surface((LARGURA // 4, ALTURA // 4))
    m.fill((90, 55, 20))
    sorteio = random.Random(7)                 # sempre o mesmo desenho
    cores = [(245, 190, 50), (235, 170, 40), (220, 150, 35), (200, 130, 30), (150, 95, 30), (120, 75, 25)]
    r = 8
    larg, alt = math.sqrt(3) * r, 1.5 * r
    lin, y = 0, 0.0
    while y < m.get_height() + r:
        x = larg / 2 if lin % 2 else 0.0
        while x < m.get_width() + larg:
            pts = [(x + (r - 1) * math.cos(math.radians(30 + 60 * k)),
                    y + (r - 1) * math.sin(math.radians(30 + 60 * k))) for k in range(6)]
            cor = sorteio.choice(cores)
            pygame.draw.polygon(m, cor, pts)
            if cor[0] >= 235:                  # brilho nos favos cheios de mel
                m.set_at((int(x) - 3, int(y) - 3), (255, 230, 140))
            x += larg
        y += alt
        lin += 1
    return pygame.transform.scale(m, (LARGURA, ALTURA))

fundo_favos = criar_fundo_favos()
fonte_logo = criar_fonte(84)
fonte_menu = criar_fonte(30)

BOTOES_MENU = []
for _i, _nome in enumerate(["Jogar", "Opções", "Sair"]):
    _r = pygame.Rect(0, 0, 300, 62)
    _r.center = (LARGURA // 2, 345 + _i * 84)
    BOTOES_MENU.append((_nome, _r))

OPCOES = pygame.Rect(0, 0, 480, 300)
OPCOES.center = (LARGURA // 2, 430)
CHECK_SOM = pygame.Rect(OPCOES.left + 60, OPCOES.top + 82, 32, 32)
BARRA_VOL = pygame.Rect(OPCOES.left + 60, OPCOES.top + 172, 290, 14)
VOLTAR_OP = pygame.Rect(0, 0, 200, 50)
VOLTAR_OP.midbottom = (OPCOES.centerx, OPCOES.bottom - 22)

ESCURECER_MENU = pygame.Surface((LARGURA, ALTURA), pygame.SRCALPHA)
ESCURECER_MENU.fill((30, 18, 6, 110))

def desenhar_titulo_jogo(surf, texto, pos):
    """Título com contorno marrom, sombra e letras amarelas. 'pos' = canto esquerdo, no meio da altura."""
    img = fonte_logo.render(texto, False, (250, 205, 60))
    rect = img.get_rect(midleft=pos)
    contorno = fonte_logo.render(texto, False, (70, 40, 15))
    for dx, dy in ((-4, 0), (4, 0), (0, -4), (0, 4), (-4, -4), (4, 4), (-4, 4), (4, -4), (0, 8), (4, 8), (-4, 8)):
        surf.blit(contorno, rect.move(dx, dy))
    surf.blit(fonte_logo.render(texto, False, (190, 115, 30)), rect.move(0, 4))
    surf.blit(img, rect)
    return rect

def desenhar_botao_menu(surf, rect, texto, hover):
    pygame.draw.rect(surf, (50, 30, 10), rect.move(5, 5))
    pygame.draw.rect(surf, (165, 100, 40) if hover else (120, 72, 36), rect)
    pygame.draw.rect(surf, (255, 225, 110) if hover else (250, 195, 60), rect, width=4)
    pygame.draw.rect(surf, (190, 125, 55) if hover else (145, 92, 45), (rect.left + 4, rect.top + 4, rect.width - 8, 4))
    desenhar_texto(surf, fonte_menu, texto, (255, 235, 150), rect.center, "center", sombra=(60, 35, 10))

def desenhar_menu(surf, mouse, agora):
    surf.blit(fundo_favos, (0, 0))
    surf.blit(ESCURECER_MENU, (0, 0))

    # abelhinhas voando ao fundo
    t = agora / 1000
    for k, (vel, base, fase) in enumerate([(70, 250, 0), (95, 560, 2), (55, 640, 4), (80, 300, 1)]):
        x = (t * vel + k * 330) % (LARGURA + 120) - 60
        y = base + math.sin(t * 2 + fase) * 18
        spr = SPRITES_DIR["abelha"]
        surf.blit(spr, spr.get_rect(center=(int(x), int(y))))

    # título com a abelha de terno ao lado
    largura_titulo = fonte_logo.size("Beesiness")[0]
    total = img_mascote.get_width() + 30 + largura_titulo
    x0 = (LARGURA - total) // 2
    cy = 130
    surf.blit(img_mascote, img_mascote.get_rect(midleft=(x0, cy + int(math.sin(t * 3) * 4))))
    desenhar_titulo_jogo(surf, "Beesiness", (x0 + img_mascote.get_width() + 30, cy))
    desenhar_texto(surf, fonte_titulo, "Conserte os bugs da colmeia!", (255, 235, 150),
                   (LARGURA // 2, 228), "center", sombra=(60, 35, 10))

    if opcoes_abertas:
        desenhar_opcoes(surf, mouse)
    else:
        for nome, r in BOTOES_MENU:
            desenhar_botao_menu(surf, r, nome, r.collidepoint(mouse))

def desenhar_opcoes(surf, mouse):
    p = OPCOES
    pygame.draw.rect(surf, (50, 30, 10), p.move(6, 6))
    pygame.draw.rect(surf, (95, 58, 25), p)
    pygame.draw.rect(surf, (250, 195, 60), p, width=4)
    desenhar_texto(surf, fonte_hud, "Opções", (255, 225, 110), (p.centerx, p.top + 38), "center", sombra=(60, 35, 10))

    # som ligado / desligado
    pygame.draw.rect(surf, (40, 25, 10), CHECK_SOM)
    pygame.draw.rect(surf, (250, 195, 60), CHECK_SOM, width=3)
    if som_ligado:
        x, y = CHECK_SOM.topleft
        pygame.draw.lines(surf, (120, 230, 120), False, [(x + 7, y + 16), (x + 13, y + 23), (x + 25, y + 8)], 4)
    desenhar_texto(surf, fonte, "Som " + ("ligado" if som_ligado else "desligado"), (255, 235, 150),
                   (CHECK_SOM.right + 16, CHECK_SOM.centery), "midleft")

    # volume
    ativo = som_ligado
    desenhar_texto(surf, fonte, "Volume", (255, 235, 150) if ativo else (170, 140, 110),
                   (BARRA_VOL.left, BARRA_VOL.top - 26), "midleft")
    pygame.draw.rect(surf, (40, 25, 10), BARRA_VOL)
    cheio = int(BARRA_VOL.width * volume)
    pygame.draw.rect(surf, (250, 200, 60) if ativo else (130, 110, 90),
                     (BARRA_VOL.left, BARRA_VOL.top, cheio, BARRA_VOL.height))
    pygame.draw.rect(surf, (250, 195, 60), BARRA_VOL, width=2)
    pino = pygame.Rect(0, 0, 18, 32)
    pino.center = (BARRA_VOL.left + cheio, BARRA_VOL.centery)
    pygame.draw.rect(surf, (255, 240, 180) if ativo else (170, 150, 130), pino)
    pygame.draw.rect(surf, (70, 40, 15), pino, width=2)
    desenhar_texto(surf, fonte, f"{int(round(volume * 100))}%", (255, 235, 150) if ativo else (170, 140, 110),
                   (BARRA_VOL.right + 22, BARRA_VOL.centery), "midleft")

    desenhar_botao_menu(surf, VOLTAR_OP, "Voltar", VOLTAR_OP.collidepoint(mouse))

def ajustar_volume(x):
    global volume
    volume = max(0.0, min(1.0, (x - BARRA_VOL.left) / BARRA_VOL.width))
    aplicar_volume()

def tratar_evento_menu(ev, mouse):
    """Trata um evento da tela inicial. Devolve False se o jogador escolheu Sair."""
    global modo, opcoes_abertas, arrastando_volume, som_ligado, hist_pag, hist_chars
    if opcoes_abertas:
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if CHECK_SOM.inflate(220, 10).collidepoint(mouse):          # caixinha ou o texto ao lado
                som_ligado = not som_ligado
                aplicar_volume()
            elif BARRA_VOL.inflate(24, 30).collidepoint(mouse):
                arrastando_volume = True
                ajustar_volume(mouse[0])
            elif VOLTAR_OP.collidepoint(mouse):
                opcoes_abertas = False
        elif ev.type == pygame.MOUSEMOTION and arrastando_volume:
            ajustar_volume(mouse[0])
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            arrastando_volume = False
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            opcoes_abertas = False
        return True
    if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
        for nome, r in BOTOES_MENU:
            if r.collidepoint(mouse):
                if nome == "Jogar":
                    reiniciar_jogo()
                    modo = "historia"
                    hist_pag, hist_chars = 0, 0.0
                elif nome == "Opções":
                    opcoes_abertas = True
                else:
                    return False
    return True

# ---------- História (o chefe explica o trabalho) ----------
NOME_CHEFE = "Seu Abelardo, o chefe"
HISTORIA = [
    "Bzzz... Olá! Seja bem-vindo à Beesiness! Eu sou o Seu Abelardo, dono desta empresa há mais de quarenta primaveras.",
    "Nosso sistema cuida de tudo na colmeia: o mel, as transações, as mensagens, os dados... E ultimamente ele está cheio de bugs!",
    "Falhas de segurança, transações duplicadas, sistema travando, dados sumindo... Por isso contratei você, nosso novo desenvolvedor!",
    "Você terá 5 dias de trabalho, das 8h às 17h. No computador, abra o app Bugs para ver a lista de problemas a resolver.",
    "Cada problema tem uma pergunta e um minigame. Cada tarefa gasta tempo e energia, então escolha bem! Com as moedas que ganhar, pode comprar itens no Shop.",
    "Seu objetivo: concluir pelo menos 75% das tarefas até o fim do quinto dia. Assim a colmeia volta a funcionar. Conto com você! Bzzz!",
]
HIST_VEL = 45             # letras por segundo
CAIXA_HIST = pygame.Rect(0, ALTURA - 200, LARGURA, 200)
RETRATO_HIST = pygame.Rect(24, CAIXA_HIST.top + 18, 150, 164)
ESCURECER_HIST = pygame.Surface((LARGURA, CAIXA_HIST.top), pygame.SRCALPHA)
ESCURECER_HIST.fill((0, 0, 0, 90))

def avancar_historia():
    """Clique na história: termina de escrever a página ou passa para a próxima."""
    global hist_pag, hist_chars, modo
    if hist_chars < len(HISTORIA[hist_pag]):
        hist_chars = len(HISTORIA[hist_pag])
    else:
        hist_pag += 1
        hist_chars = 0.0
        if hist_pag >= len(HISTORIA):
            modo = "jogo"

def desenhar_historia(surf, agora):
    surf.blit(ESCURECER_HIST, (0, 0))
    c = CAIXA_HIST
    pygame.draw.rect(surf, (45, 28, 12), c)
    pygame.draw.rect(surf, (250, 195, 60), c, width=4)
    pygame.draw.rect(surf, (120, 72, 36), c.inflate(-12, -12), width=2)

    # retrato do chefe
    pygame.draw.rect(surf, (140, 200, 235), RETRATO_HIST)
    pygame.draw.rect(surf, (250, 195, 60), RETRATO_HIST, width=3)
    surf.blit(img_chefe, img_chefe.get_rect(midbottom=(RETRATO_HIST.centerx, RETRATO_HIST.bottom + 4)))

    # nome e fala (aparece letra por letra)
    x = RETRATO_HIST.right + 26
    desenhar_texto(surf, fonte_titulo, NOME_CHEFE, (255, 225, 90), (x, c.top + 22), sombra=(20, 12, 4))
    texto = HISTORIA[hist_pag][:int(hist_chars)]
    y = c.top + 64
    for linha in quebrar_texto(texto, fonte, c.right - 40 - x):
        desenhar_texto(surf, fonte, linha, BRANCO, (x, y))
        y += fonte.get_linesize() + 6

    desenhar_texto(surf, fonte_mini, f"{hist_pag + 1}/{len(HISTORIA)}", (200, 170, 120), (x, c.bottom - 24), "midleft")
    if hist_chars >= len(HISTORIA[hist_pag]) and (agora // 450) % 2 == 0:
        dica = "Clique para começar  >" if hist_pag == len(HISTORIA) - 1 else "Clique para continuar  >"
        desenhar_texto(surf, fonte_peq, dica, (255, 225, 90), (c.right - 26, c.bottom - 24), "midright")

# ---------- Pause ----------
BOTAO_PLAY = pygame.Rect(0, 0, 140, 140)
BOTAO_PLAY.center = (LARGURA // 2, ALTURA // 2 + 20)
ESCURECER_PAUSA = pygame.Surface((LARGURA, ALTURA), pygame.SRCALPHA)
ESCURECER_PAUSA.fill((0, 0, 0, 170))

def desenhar_botao_pause(surf, hover):
    b = BOTAO_PAUSE
    pygame.draw.rect(surf, (20, 22, 30), b.move(4, 4))
    pygame.draw.rect(surf, (55, 62, 82) if hover else (30, 34, 46), b)
    pygame.draw.rect(surf, (255, 225, 90) if hover else (120, 130, 150), b, width=3)
    for dx in (-8, 4):
        pygame.draw.rect(surf, BRANCO, (b.centerx + dx, b.top + 13, 5, b.height - 26))

def desenhar_pausa(surf, mouse):
    surf.blit(ESCURECER_PAUSA, (0, 0))
    desenhar_texto(surf, fonte_hud, "Jogo pausado", (255, 225, 90), (LARGURA // 2, BOTAO_PLAY.top - 50), "center")
    hover = BOTAO_PLAY.collidepoint(mouse)
    b = BOTAO_PLAY
    pygame.draw.rect(surf, (50, 30, 10), b.move(6, 6))
    pygame.draw.rect(surf, (255, 220, 100) if hover else (250, 195, 60), b)
    pygame.draw.rect(surf, (70, 40, 15), b, width=5)
    cx, cy = b.center
    pygame.draw.polygon(surf, (70, 40, 15), [(cx - 24, cy - 36), (cx - 24, cy + 36), (cx + 36, cy)])
    desenhar_texto(surf, fonte, "Clique na seta para continuar", (220, 220, 230),
                   (LARGURA // 2, b.bottom + 40), "center")

# ======================================================================
# LOOP PRINCIPAL
# ======================================================================
iniciar_musica()
dt = 0.0
rodando = True
while rodando:
    agora = pygame.time.get_ticks()
    mouse_real = pygame.mouse.get_pos()

    # ---------- Tela inicial ----------
    if modo == "menu":
        pygame.mouse.set_visible(True)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or not tratar_evento_menu(ev, mouse_real):
                rodando = False
        desenhar_menu(janela, mouse_real, agora)
        pygame.display.flip()
        dt = relogio.tick(60) / 1000
        continue

    dentro = TELA_PC.collidepoint(mouse_real)
    cursor = posicao_virtual()
    # esconde o mouse real só dentro da tela do computador (e quando nada está por cima)
    pygame.mouse.set_visible(pausado or modo == "historia" or not dentro)

    for ev in pygame.event.get():
        if ev.type == pygame.QUIT:
            rodando = False

        elif pausado:
            # pausado: só a seta (ou a tecla P) volta ao jogo
            clicou_play = ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and BOTAO_PLAY.collidepoint(mouse_real)
            if clicou_play or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_p):
                pausado = False

        elif modo == "historia":
            # história: clique, Enter ou Espaço avança
            clicou = ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
            tecla = ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE)
            if clicou or tecla:
                avancar_historia()

        elif ((ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and BOTAO_PAUSE.collidepoint(mouse_real))
              or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_p)):
            pausado = True

        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_r:
            reiniciar_jogo()      # só para testes: recomeça o jogo

        elif estado == "aviso":
            # tela escura: qualquer clique, Enter ou Espaço continua
            clicou = ev.type == pygame.MOUSEBUTTONDOWN
            tecla = ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE)
            if (clicou or tecla) and agora - aviso_inicio > 700:
                estado = "jogando"

        elif estado == "fim":
            # acabou o jogo: R joga de novo, M volta para a tela inicial
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_m:
                modo = "menu"

        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            if tela == "pergunta":
                if acertou:
                    finalizar_desafio(PONTOS_DESAFIO // 2)   # só respondeu a pergunta: 50%
                else:
                    tela = "inicio"
                    lista_aberta = True
            elif tela == "inicio":
                if shop_item is not None:
                    shop_item = None
                elif shop_aberta:
                    shop_aberta = False
                elif detalhe_idx is not None:
                    detalhe_idx = None
                elif lista_aberta:
                    lista_aberta = False

        elif (ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and tela == "minigame"
              and minigame is not None and "soltar" in minigame_api):
            pontos_finais = minigame_api["soltar"](minigame, cursor)
            if pontos_finais is not None:
                finalizar_desafio(pontos_finais)

        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and dentro and tela == "pergunta":
            if FECHAR_P.collidepoint(cursor) or VOLTAR_P.collidepoint(cursor):
                if acertou:
                    finalizar_desafio(PONTOS_DESAFIO // 2)   # só respondeu a pergunta: 50%
                else:
                    tela = "inicio"
                    lista_aberta = True
            elif acertou and MINIGAME_P.collidepoint(cursor):
                tela = "minigame"
                minigame_api = MINIGAMES.get(desafio_atual["num"])
                minigame = minigame_api["criar"]() if minigame_api else None
            elif not acertou:
                for i, ret in enumerate(pergunta_layout["retangulos"]):
                    if ret.collidepoint(cursor):
                        if i == desafio_atual["correta"]:
                            acertou = True
                            escolhida = i
                        else:
                            finalizar_desafio(0)     # errou: perde tempo e energia
                        break

        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and dentro and tela == "minigame":
            if minigame is not None:
                pontos_finais = minigame_api["clicar"](minigame, cursor)
                if pontos_finais is not None:
                    finalizar_desafio(pontos_finais)
            elif BOTAO_CONCLUIR.collidepoint(cursor):
                finalizar_desafio(PONTOS_DESAFIO)
            elif BOTAO_SAIR.collidepoint(cursor):
                finalizar_desafio(PONTOS_DESAFIO // 2)

        elif ev.type == pygame.MOUSEBUTTONDOWN and dentro and tela == "inicio":
            if ev.button == 1:  # botão esquerdo
                if shop_item is not None:                 # detalhes de um item da loja
                    if FECHAR_DET_SHOP.collidepoint(cursor):
                        shop_item = None
                    elif BOTAO_COMPRAR.collidepoint(cursor):
                        comprar_item(LOJA[shop_item])
                elif shop_aberta:                         # janela da loja
                    if FECHAR_SHOP.collidepoint(cursor):
                        shop_aberta = False
                    else:
                        for i in range(len(LOJA)):
                            if rect_item_shop(i).collidepoint(cursor):
                                shop_item = i
                elif detalhe_idx is not None:
                    d_sel = DESAFIOS[detalhe_idx]
                    pode = d_sel["pontos"] < PONTOS_DESAFIO and pode_fazer(d_sel, minutos, energia)
                    if FECHAR_DETALHE.collidepoint(cursor):
                        detalhe_idx = None
                    elif BOTAO_SELECIONAR.collidepoint(cursor) and pode:
                        desafio_atual = d_sel
                        pergunta_layout = montar_pergunta(desafio_atual)
                        erradas = set()
                        acertou = False
                        escolhida = None
                        tela = "pergunta"
                        detalhe_idx = None
                        lista_aberta = False
                elif lista_aberta and LISTA.collidepoint(cursor):
                    if FECHAR_LISTA.collidepoint(cursor):
                        lista_aberta = False
                    else:
                        for i in range(len(DESAFIOS)):
                            if rect_linha(i).collidepoint(cursor):
                                detalhe_idx = i
                elif ICONE_SHOP.collidepoint(cursor):
                    shop_aberta = True
                    lista_aberta = False
                elif ICONE.collidepoint(cursor):
                    lista_aberta = not lista_aberta

            elif ev.button == 3:  # botão direito também abre os detalhes
                if lista_aberta and detalhe_idx is None:
                    for i in range(len(DESAFIOS)):
                        if rect_linha(i).collidepoint(cursor):
                            detalhe_idx = i

    # ---------- Atualização (nada anda enquanto está pausado) ----------
    if not pausado:
        if modo == "historia" and hist_pag < len(HISTORIA):
            hist_chars = min(len(HISTORIA[hist_pag]), hist_chars + HIST_VEL * dt)
        if modo == "jogo" and estado == "jogando" and tela == "minigame" and minigame is not None:
            minigame_api["atualizar"](minigame, dt)

    # ---------- Desenho ----------
    janela.blit(fundo_cenario, (0, 0))

    janela.set_clip(TELA_PC)  # tudo da tela do computador fica dentro do retângulo
    janela.blit(fundo_tela, TELA_PC.topleft)
    desenhar_barra_tarefas(janela)
    desenhar_indicador_dia(janela, dia)

    # sem destaque nos ícones quando há uma janela aberta por cima
    sobre_janela = (tela != "inicio" or detalhe_idx is not None or shop_aberta
                    or (lista_aberta and LISTA.collidepoint(cursor)))
    cursor_apps = (-1, -1) if sobre_janela else cursor

    desenhar_app(janela, ICONE, "Bugs", COR_BUGS, icone_bug, cursor_apps, img_icone)
    desenhar_app(janela, ICONE_SHOP, "Shop", COR_SHOP, icone_carrinho, cursor_apps)
    for nome, rect, cor, icone in APPS_DECOR:
        desenhar_app(janela, rect, nome, cor, icone, cursor_apps)

    if agora < cafe_popup_ate:
        desenhar_cafe(janela, cafe_popup_pct)

    # janelas
    if tela == "inicio":
        cursor_lista = cursor if detalhe_idx is None else (-1, -1)  # sem hover na lista se o detalhe está aberto
        if lista_aberta:
            desenhar_lista(janela, cursor_lista, minutos, energia)
        if detalhe_idx is not None:
            desenhar_detalhe(janela, cursor, detalhe_idx, minutos, energia)
        if shop_aberta:
            desenhar_shop(janela, cursor if shop_item is None else (-1, -1), moedas_disponiveis())
        if shop_item is not None:
            desenhar_detalhe_shop(janela, cursor, LOJA[shop_item], moedas_disponiveis(), energia)
    elif tela == "pergunta":
        desenhar_pergunta(janela, cursor, desafio_atual, pergunta_layout, erradas, acertou, escolhida)
    elif tela == "minigame":
        if minigame is not None:
            minigame_api["desenhar"](janela, cursor, minigame)
        else:
            desenhar_minigame(janela, cursor, desafio_atual)

    if agora < toast_ate:                     # por cima das janelas, para sempre aparecer
        desenhar_toast(janela, toast_texto, toast_verde)

    # cursor virtual
    if img_cursor:
        janela.blit(img_cursor, cursor)
    else:
        x, y = cursor
        pygame.draw.polygon(janela, BRANCO, [(x, y), (x, y + 18), (x + 12, y + 13)])
    janela.set_clip(None)

    # HUD fora da tela do computador
    desenhar_hud(janela, minutos, energia, moedas_disponiveis())
    if modo == "jogo":
        desenhar_botao_pause(janela, not pausado and BOTAO_PAUSE.collidepoint(mouse_real))

    # tela escura com o aviso de dias
    if estado != "jogando":
        desenhar_aviso(janela, aviso, agora - aviso_inicio)

    if modo == "historia":
        desenhar_historia(janela, agora)
    if pausado:
        desenhar_pausa(janela, mouse_real)

    pygame.display.flip()
    dt = relogio.tick(60) / 1000

pygame.quit()