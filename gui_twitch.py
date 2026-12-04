# gui_twitch.py
#
# Tela "Ação do evento": lista os eventos do perfil e edita a ação de cada um.
#
# Cada evento tem: imagem (calibrada no próprio evento), ponto de clique,
# mensagem e modo. O modo "Uma vez" executa clique + mensagem quando a imagem
# aparece. O modo "Periódica" clica uma vez e depois envia a mensagem a cada
# intervalo, durante a duração escolhida.
#
# Herança: o evento sem ponto de clique usa o do primeiro evento. Imagem e
# mensagem nunca são herdadas.

import threading
import tkinter as tk
from tkinter import simpledialog

import customtkinter as ctk

import acao_twitch as at
import calibracao
import perfis
import rolagem
import theme

SEGUNDOS_CONTAGEM = 3
TEXTO_PADRAO_PRINCIPAL = "!abrir"
TEXTO_PADRAO_OUTROS = "!atacar"
DURACAO_PADRAO = 90
INTERVALO_PADRAO = 30


class TelaTwitchMixin:

    # ------------------------------------------------------------------
    # Construção
    # ------------------------------------------------------------------
    def _construir_tela_twitch(self, tela):
        self._acao_ocupado = False

        self._cabecalho_com_voltar(
            tela, "AÇÃO DO EVENTO",
            ao_voltar=lambda: self._mostrar_tela(self.tela_configuracoes),
        )

        conteudo = rolagem.area_rolavel(
            tela, theme.BG_APP, fill="both", expand=True, padx=20, pady=(0, 16),
        )

        self._acao_lbl_contexto = ctk.CTkLabel(
            conteudo, text="", font=theme.font_corpo_bold(13),
            text_color=theme.TEXT_PRIMARY, wraplength=360, justify="left",
        )
        self._acao_lbl_contexto.pack(anchor="w", pady=(4, 12))

        # 1. Eventos do perfil: marque o que deve ficar ativo
        card0 = self._acao_card(conteudo, "1. Eventos do perfil")
        ctk.CTkLabel(
            card0,
            text="Marque \"ativo\" nos eventos que devem rodar. Cada um usa a própria imagem.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, anchor="w")
        self._acao_lista = ctk.CTkFrame(card0, fg_color="transparent")
        self._acao_lista.pack(padx=16, pady=(8, 4), fill="x")
        ctk.CTkButton(
            card0, text="+ Novo evento", width=260,
            command=self._acao_novo_evento,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(4, 14))

        # 2. Imagem (calibração do próprio evento)
        card1 = self._acao_card(conteudo, "2. Imagem do evento")
        self._acao_lbl_imagem = ctk.CTkLabel(
            card1, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
        )
        self._acao_lbl_imagem.pack(padx=16, anchor="w")
        ctk.CTkLabel(
            card1,
            text="A imagem é calibrada na tela de Calibração. Ela não é herdada.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(2, 0))
        ctk.CTkButton(
            card1, text="Abrir calibração", width=260,
            command=lambda: self._mostrar_tela(
                self.tela_calibracao, ao_entrar=self._preparar_tela_calibracao,
            ),
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(8, 14))

        # 3. Ponto de clique
        card2 = self._acao_card(conteudo, "3. Onde clicar")
        self._acao_lbl_clique = ctk.CTkLabel(
            card2, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        )
        self._acao_lbl_clique.pack(padx=16, anchor="w")
        ctk.CTkButton(
            card2, text="Marcar ponto de clique", width=260,
            command=self._acao_marcar_clique,
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(8, 14))

        # 4. Mensagem
        card3 = self._acao_card(conteudo, "4. Mensagem")
        self._acao_var_texto = ctk.StringVar(value="")
        ctk.CTkEntry(
            card3, textvariable=self._acao_var_texto, width=260,
            font=theme.font_corpo(13),
        ).pack(padx=16, anchor="w")
        ctk.CTkButton(
            card3, text="Salvar mensagem", width=260,
            command=self._acao_salvar_texto,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(8, 4))
        ctk.CTkLabel(
            card3, text="O Enter é sempre pressionado depois da mensagem.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
        ).pack(padx=16, pady=(0, 14), anchor="w")

        # 5. Quando detectar
        card4 = self._acao_card(conteudo, "5. Quando detectar")
        self._acao_var_tipo = ctk.StringVar(value="Uma vez")
        ctk.CTkLabel(
            card4, text="Como o evento executa", font=theme.font_corpo_bold(12),
            text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w")
        ctk.CTkOptionMenu(
            card4, variable=self._acao_var_tipo, values=["Uma vez", "Periódica"],
            width=260, command=lambda _: self._acao_atualizar_descricao_tipo(),
            fg_color=theme.BG_APP, button_color=theme.GRAY_BTN,
            button_hover_color=theme.GRAY_BTN_HOVER, text_color=theme.TEXT_PRIMARY,
            font=theme.font_corpo(13),
        ).pack(padx=16, anchor="w", pady=(4, 4))
        self._acao_lbl_tipo = ctk.CTkLabel(
            card4, text="", font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        )
        self._acao_lbl_tipo.pack(padx=16, anchor="w", pady=(0, 10))

        self._acao_var_duracao = ctk.StringVar(value=str(DURACAO_PADRAO))
        self._acao_var_intervalo = ctk.StringVar(value=str(INTERVALO_PADRAO))
        self._acao_frame_periodica = ctk.CTkFrame(card4, fg_color="transparent")
        self._acao_bloco_campo(
            self._acao_frame_periodica, "Duração (segundos)", self._acao_var_duracao,
            "Por quanto tempo as mensagens continuam depois do clique. "
            "Ex.: 90 = 1 minuto e 30 segundos.",
        )
        self._acao_bloco_campo(
            self._acao_frame_periodica, "Intervalo (segundos)", self._acao_var_intervalo,
            "De quantos em quantos segundos a mensagem é enviada. "
            "Ex.: 30 = uma mensagem a cada 30 segundos. Com duração 90 e intervalo 30, "
            "as mensagens saem em 0, 30, 60 e 90 segundos.",
        )

        ctk.CTkLabel(
            card4, text="Variação", font=theme.font_corpo_bold(12),
            text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w", pady=(12, 0))
        ctk.CTkLabel(
            card4,
            text="Controla quando o evento executa, mesmo que a imagem apareça várias vezes.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(2, 8))

        self._acao_var_a_cada = ctk.StringVar(value="1")
        self._acao_var_intervalo_min = ctk.StringVar(value="0")
        self._acao_bloco_campo(
            card4, "Executar a cada N aparições da imagem", self._acao_var_a_cada,
            "Quantas vezes a imagem precisa aparecer para o evento executar. "
            "1 = executa em toda aparição. 2 = executa só na 1ª, 3ª, 5ª... aparição "
            "(uma sim, uma não). 3 = executa na 1ª, 4ª, 7ª... aparição. "
            "As aparições que não executam continuam sendo contadas.",
        )
        self._acao_bloco_campo(
            card4, "Intervalo mínimo entre execuções (segundos)", self._acao_var_intervalo_min,
            "Tempo mínimo que precisa passar desde a última execução para o evento "
            "executar de novo. Ex.: 600 = nunca executa outra vez antes de 10 minutos. "
            "0 = sem limite de tempo. As aparições dentro desse tempo são ignoradas.",
        )

        ctk.CTkButton(
            card4, text="Salvar modo e variação", width=260,
            command=self._acao_salvar_modo,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(12, 14))

        # 5b. Tempo de espera
        card45 = self._acao_card(conteudo, "Tempo de espera")
        ctk.CTkLabel(
            card45,
            text="Quanto tempo o evento espera depois que a imagem aparece. "
                 "Útil para dar tempo de uma variação ou de uma animação da tela.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(0, 6))
        self._acao_var_espera_clique = ctk.StringVar(value="0")
        self._acao_var_espera_mensagem = ctk.StringVar(value="0")
        self._acao_bloco_campo(
            card45, "Espera antes do clique (segundos)", self._acao_var_espera_clique,
            "Tempo entre a aparição da imagem e o clique. "
            "Ex.: 5 = clica 5 segundos depois que a imagem aparece. 0 = clica logo.",
        )
        self._acao_bloco_campo(
            card45, "Espera antes da mensagem (segundos)", self._acao_var_espera_mensagem,
            "Tempo entre o clique e o envio da primeira mensagem. "
            "Ex.: 6 = envia a mensagem 6 segundos depois do clique. 0 = envia logo.",
        )
        ctk.CTkButton(
            card45, text="Salvar tempo de espera", width=260,
            command=self._acao_salvar_espera,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(10, 14))

        # 6. Teste
        card5 = self._acao_card(conteudo, "6. Testar")
        ctk.CTkButton(
            card5, text="Testar agora (envia em 3 s)", width=260,
            command=self._acao_testar,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(0, 6))
        ctk.CTkLabel(
            card5,
            text="Envia uma vez, depois da contagem, na janela que estiver ativa. "
                 "Deixe a janela de destino em primeiro plano.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, pady=(0, 14), anchor="w")

        self._acao_msg = ctk.CTkLabel(
            conteudo, text="", font=theme.font_corpo_bold(12),
            text_color=theme.YELLOW_ALERT, wraplength=360, justify="left",
        )
        self._acao_msg.pack(anchor="w", pady=(12, 0))

        # Textos explicativos acompanham a largura da janela, para não ficarem espremidos.
        self._acao_conteudo = conteudo
        conteudo.bind("<Configure>", self._acao_ajustar_textos)

        # Reavalia o modo depois que a janela principal estiver montada.
        self.after(600, self._aplicar_modo_acao)

    def _acao_ajustar_textos(self, event):
        largura = max(180, event.width - 70)
        for rotulo in self._acao_rotulos_com_quebra(self._acao_conteudo):
            rotulo.configure(wraplength=largura)

    def _acao_rotulos_com_quebra(self, pai):
        """Rótulos que têm quebra de linha definida (os textos explicativos)."""
        achados = []
        for filho in pai.winfo_children():
            if isinstance(filho, ctk.CTkLabel):
                try:
                    if int(filho.cget("wraplength") or 0) > 0:
                        achados.append(filho)
                except (ValueError, TypeError):
                    pass
            achados.extend(self._acao_rotulos_com_quebra(filho))
        return achados

    def _acao_bloco_campo(self, parent, titulo, variavel, explicacao):
        """Título, caixa de texto e explicação, empilhados."""
        ctk.CTkLabel(
            parent, text=titulo, font=theme.font_corpo_bold(12),
            text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w", pady=(6, 2))
        ctk.CTkEntry(parent, textvariable=variavel, width=260).pack(padx=16, anchor="w")
        ctk.CTkLabel(
            parent, text=explicacao, font=theme.font_corpo(11),
            text_color=theme.TEXT_MUTED, wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(2, 4))

    def _acao_atualizar_descricao_tipo(self):
        periodica = self._acao_var_tipo.get() == "Periódica"
        if periodica:
            texto = ("Periódica: quando a imagem aparece, o app clica no ponto uma vez e "
                     "depois envia a mensagem repetidamente, a cada intervalo, até a "
                     "duração terminar.")
            self._acao_frame_periodica.pack(anchor="w", after=self._acao_lbl_tipo)
        else:
            texto = ("Uma vez: quando a imagem aparece, o app clica no ponto e envia a "
                     "mensagem uma única vez.")
            self._acao_frame_periodica.pack_forget()
        self._acao_lbl_tipo.configure(text=texto)

    def _acao_card(self, parent, titulo):
        card = ctk.CTkFrame(
            parent, fg_color=theme.BG_CARD, corner_radius=14,
            border_width=1, border_color=theme.BORDER_CARD,
        )
        card.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(
            card, text=titulo, font=theme.font_corpo_bold(13),
            text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, pady=(14, 8), anchor="w")
        return card

    # ------------------------------------------------------------------
    # Dados
    # ------------------------------------------------------------------
    def _acao_de(self, nome_evento: str) -> dict:
        """Ação salva de um evento, com os padrões preenchidos."""
        bruta = perfis.carregar_acao_evento(self._perfil_ativo, nome_evento) or {}
        principal = perfis.evento_principal(self._perfil_ativo)
        padrao_texto = TEXTO_PADRAO_PRINCIPAL if nome_evento == principal else TEXTO_PADRAO_OUTROS
        return {
            "ativa": bool(bruta.get("ativa", False)),
            "clique": bruta.get("clique"),
            "texto": bruta.get("texto") or padrao_texto,
            "tipo": bruta.get("tipo", "unica"),
            "duracao_s": int(bruta.get("duracao_s", DURACAO_PADRAO)),
            "intervalo_s": int(bruta.get("intervalo_s", INTERVALO_PADRAO)),
            "a_cada_n": int(bruta.get("a_cada_n", 1)),
            "intervalo_minimo_s": int(bruta.get("intervalo_minimo_s", 0)),
            "atraso_clique_s": int(bruta.get("atraso_clique_s", 0)),
            "atraso_mensagem_s": int(bruta.get("atraso_mensagem_s", 0)),
        }

    def _acao_carregar(self) -> dict:
        return self._acao_de(self._evento_ativo)

    def _acao_salvar_de(self, nome_evento: str, acao: dict) -> None:
        perfis.salvar_acao_evento(self._perfil_ativo, nome_evento, acao)

    def _acao_salvar(self, acao: dict) -> None:
        self._acao_salvar_de(self._evento_ativo, acao)

    def _acao_efetiva(self, nome_evento: str) -> dict:
        """Ação com o clique herdado do primeiro evento, se for o caso."""
        base = self._acao_de(nome_evento)
        if base["clique"] is None:
            principal = perfis.evento_principal(self._perfil_ativo)
            if principal and principal != nome_evento:
                base["clique"] = self._acao_de(principal)["clique"]
        return base

    def _acao_mostrar_msg(self, texto, cor=None):
        self._acao_msg.configure(text=texto, text_color=cor or theme.YELLOW_ALERT)

    def _acao_aviso_reinicio(self):
        if self._monitores_eventos:
            self._acao_mostrar_msg(
                "Pare e inicie a captura para aplicar a mudança.", theme.YELLOW_ALERT,
            )

    # ------------------------------------------------------------------
    # Atualização da tela
    # ------------------------------------------------------------------
    def _acao_preparar(self):
        """Chamado toda vez que a tela abre: mostra o estado atual."""
        self._acao_lbl_contexto.configure(
            text=f"Perfil: {self._perfil_ativo}   ·   Evento exibido: {self._evento_ativo}",
        )
        self._acao_reconstruir_eventos()

        if calibracao.existe_calibracao_salva(self._perfil_ativo, self._evento_ativo):
            self._acao_lbl_imagem.configure(text="Imagem calibrada", text_color=theme.GREEN_OK)
        else:
            self._acao_lbl_imagem.configure(
                text="Imagem não calibrada: calibre antes de ativar este evento",
                text_color=theme.YELLOW_ALERT,
            )

        self._acao_atualizar_clique()

        acao = self._acao_carregar()
        self._acao_var_texto.set(acao["texto"])
        self._acao_var_tipo.set("Periódica" if acao["tipo"] == "periodica" else "Uma vez")
        self._acao_atualizar_descricao_tipo()
        self._acao_var_duracao.set(str(acao["duracao_s"]))
        self._acao_var_intervalo.set(str(acao["intervalo_s"]))
        self._acao_var_a_cada.set(str(acao["a_cada_n"]))
        self._acao_var_intervalo_min.set(str(acao["intervalo_minimo_s"]))
        self._acao_var_espera_clique.set(str(acao["atraso_clique_s"]))
        self._acao_var_espera_mensagem.set(str(acao["atraso_mensagem_s"]))
        self._acao_msg.configure(text="")

    def _acao_atualizar_clique(self):
        acao = self._acao_carregar()
        if acao["clique"] is not None:
            x, y = acao["clique"]
            self._acao_lbl_clique.configure(
                text=f"Ponto deste evento: ({x}, {y})", text_color=theme.GREEN_OK,
            )
            return
        efetiva = self._acao_efetiva(self._evento_ativo)
        if efetiva["clique"] is not None:
            x, y = efetiva["clique"]
            principal = perfis.evento_principal(self._perfil_ativo)
            self._acao_lbl_clique.configure(
                text=f"Herdado do evento \"{principal}\": ({x}, {y})", text_color=theme.BLUE,
            )
        else:
            self._acao_lbl_clique.configure(
                text="Não marcado", text_color=theme.TEXT_MUTED,
            )

    def _acao_reconstruir_eventos(self):
        for widget in self._acao_lista.winfo_children():
            widget.destroy()
        self._acao_vars_ativo = {}
        for ev in perfis.listar_eventos_perfil(self._perfil_ativo):
            nome = ev["nome"]
            linha = ctk.CTkFrame(self._acao_lista, fg_color="transparent")
            linha.pack(fill="x", pady=2)
            var = ctk.BooleanVar(value=self._acao_de(nome)["ativa"])
            rotulo = nome + ("  (exibido)" if nome == self._evento_ativo else "")
            ctk.CTkCheckBox(
                linha, text=rotulo, variable=var, font=theme.font_corpo(13),
                text_color=theme.TEXT_PRIMARY,
                command=lambda n=nome, v=var: self._acao_marcar_ativo(n, v),
            ).pack(side="left")
            ctk.CTkButton(
                linha, text="Editar", width=80,
                command=lambda n=nome: self._acao_editar_evento(n),
                fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right")
            self._acao_vars_ativo[nome] = var

    def _acao_editar_evento(self, nome: str):
        self._selecionar_evento(nome)
        self._acao_preparar()

    def _acao_novo_evento(self):
        nome = simpledialog.askstring("Novo evento", "Nome do evento:", parent=self)
        if not nome or not nome.strip():
            return
        try:
            perfis.criar_evento_perfil(self._perfil_ativo, nome.strip())
        except ValueError as erro:
            self._acao_mostrar_msg(str(erro), theme.RED_DANGER)
            return
        self._acao_editar_evento(perfis._nome_seguro(nome.strip()))
        self._acao_mostrar_msg(
            "Evento criado. Calibre a imagem dele e marque \"ativo\".", theme.GREEN_OK,
        )

    # ------------------------------------------------------------------
    # Ações da tela
    # ------------------------------------------------------------------
    def _acao_marcar_ativo(self, nome: str, var):
        if not var.get():
            acao = self._acao_de(nome)
            acao["ativa"] = False
            self._acao_salvar_de(nome, acao)
            self._acao_mostrar_msg(f"\"{nome}\" desativado.", theme.YELLOW_ALERT)
            self._aplicar_modo_acao()
            self._acao_aviso_reinicio()
            return

        if not calibracao.existe_calibracao_salva(self._perfil_ativo, nome):
            var.set(False)
            self._acao_mostrar_msg(
                f"Calibre a imagem de \"{nome}\" antes de ativá-lo.", theme.RED_DANGER,
            )
            return
        efetiva = self._acao_efetiva(nome)
        if efetiva["clique"] is None:
            var.set(False)
            self._acao_mostrar_msg(
                "Marque o ponto de clique (neste evento ou no primeiro).", theme.RED_DANGER,
            )
            return

        acao = self._acao_de(nome)
        acao["ativa"] = True
        self._acao_salvar_de(nome, acao)
        self._acao_mostrar_msg(f"\"{nome}\" ativo.", theme.GREEN_OK)
        self._aplicar_modo_acao()
        self._acao_aviso_reinicio()

    def _acao_contagem(self, segundos, mensagem, ao_fim):
        if segundos == 0:
            ao_fim()
            return
        self._acao_mostrar_msg(f"{mensagem} em {segundos}…")
        self.after(1000, lambda: self._acao_contagem(segundos - 1, mensagem, ao_fim))

    def _acao_marcar_clique(self):
        if self._acao_ocupado:
            return
        self._acao_ocupado = True
        self._acao_mostrar_msg("Posicione o mouse onde o app deve clicar e espere.")
        self.after(300, lambda: self._acao_contagem(
            SEGUNDOS_CONTAGEM, "Lendo o ponto de clique", self._acao_ler_clique,
        ))

    def _acao_ler_clique(self):
        self._acao_ocupado = False
        acao = self._acao_carregar()
        acao["clique"] = list(at.posicao_cursor())
        self._acao_salvar(acao)
        x, y = acao["clique"]
        self._acao_mostrar_msg(f"Ponto de clique marcado em ({x}, {y}).", theme.GREEN_OK)
        self._acao_atualizar_clique()
        self._acao_aviso_reinicio()

    def _acao_salvar_texto(self):
        texto = self._acao_var_texto.get()
        if not texto.strip():
            self._acao_mostrar_msg("A mensagem não pode ficar vazia.", theme.RED_DANGER)
            return
        acao = self._acao_carregar()
        acao["texto"] = texto
        self._acao_salvar(acao)
        self._acao_mostrar_msg("Mensagem salva.", theme.GREEN_OK)
        self._acao_aviso_reinicio()

    def _acao_salvar_modo(self):
        periodica = self._acao_var_tipo.get() == "Periódica"
        acao = self._acao_carregar()
        try:
            a_cada = int(self._acao_var_a_cada.get())
            intervalo_min = int(self._acao_var_intervalo_min.get())
            if periodica:
                duracao = int(self._acao_var_duracao.get())
                intervalo = int(self._acao_var_intervalo.get())
        except ValueError:
            self._acao_mostrar_msg("Use apenas números inteiros nos campos de tempo e variação.", theme.RED_DANGER)
            return
        if a_cada < 1:
            self._acao_mostrar_msg("\"Executar a cada N aparições\" deve ser 1 ou mais.", theme.RED_DANGER)
            return
        if intervalo_min < 0:
            self._acao_mostrar_msg("O intervalo mínimo não pode ser negativo.", theme.RED_DANGER)
            return
        if periodica:
            if intervalo < 1:
                self._acao_mostrar_msg("O intervalo deve ser de pelo menos 1 segundo.", theme.RED_DANGER)
                return
            if duracao < 0:
                self._acao_mostrar_msg("A duração não pode ser negativa.", theme.RED_DANGER)
                return
            acao["duracao_s"] = duracao
            acao["intervalo_s"] = intervalo

        acao["tipo"] = "periodica" if periodica else "unica"
        acao["a_cada_n"] = a_cada
        acao["intervalo_minimo_s"] = intervalo_min
        self._acao_salvar(acao)

        if periodica:
            envios = at.envios_periodicos(acao["duracao_s"], acao["intervalo_s"])
            self._acao_mostrar_msg(
                f"Periódica salva: {envios} envios em {acao['duracao_s']} s.", theme.GREEN_OK,
            )
        else:
            self._acao_mostrar_msg("Modo \"Uma vez\" salvo.", theme.GREEN_OK)
        self._acao_aviso_reinicio()

    def _acao_salvar_espera(self):
        try:
            clique = int(self._acao_var_espera_clique.get())
            mensagem = int(self._acao_var_espera_mensagem.get())
        except ValueError:
            self._acao_mostrar_msg("As esperas devem ser números inteiros de segundos.", theme.RED_DANGER)
            return
        if clique < 0 or mensagem < 0:
            self._acao_mostrar_msg("A espera não pode ser negativa.", theme.RED_DANGER)
            return
        acao = self._acao_carregar()
        acao["atraso_clique_s"] = clique
        acao["atraso_mensagem_s"] = mensagem
        self._acao_salvar(acao)
        self._acao_mostrar_msg(
            f"Espera salva: clique em {clique} s, mensagem {mensagem} s depois do clique.",
            theme.GREEN_OK,
        )
        self._acao_aviso_reinicio()

    def _acao_testar(self):
        if self._acao_ocupado:
            return
        efetiva = self._acao_efetiva(self._evento_ativo)
        try:
            at.montar_passos(efetiva["clique"], efetiva["texto"])
        except ValueError as erro:
            self._acao_mostrar_msg(str(erro), theme.RED_DANGER)
            return
        self._acao_ocupado = True
        self.after(300, lambda: self._acao_contagem(
            SEGUNDOS_CONTAGEM, "Clique na janela de destino agora. Enviando em",
            self._acao_executar_teste,
        ))

    def _acao_executar_teste(self):
        efetiva = self._acao_efetiva(self._evento_ativo)
        passos = at.montar_passos(efetiva["clique"], efetiva["texto"])

        def rodar():
            try:
                at.executar_passos(passos)
                resultado = ("Teste enviado.", theme.GREEN_OK)
            except Exception as erro:
                resultado = (f"Falha no teste: {erro}", theme.RED_DANGER)
            self.after(0, lambda: self._acao_finalizar_teste(*resultado))

        threading.Thread(target=rodar, daemon=True).start()

    def _acao_finalizar_teste(self, texto, cor):
        self._acao_ocupado = False
        self._acao_mostrar_msg(texto, cor)

    # ------------------------------------------------------------------
    # Tela principal: esconde o celular quando há ação ativa no perfil
    # ------------------------------------------------------------------
    def _aplicar_modo_acao(self):
        if not hasattr(self, "btn_testar_alarme"):
            return
        em_acao = any(
            at.acao_ativa(perfis.carregar_acao_efetiva(self._perfil_ativo, ev["nome"]))
            for ev in perfis.listar_eventos_perfil(self._perfil_ativo)
        )
        if em_acao:
            self.frame_conexao.pack_forget()
            self.btn_testar_alarme.configure(
                text="🔔  Testar mensagem", command=self._acao_testar,
            )
        else:
            try:
                self.frame_conexao.pack(pady=10, padx=20, fill="x", after=self.frame_controle)
            except Exception:
                self.frame_conexao.pack(pady=10, padx=20, fill="x")
            self.btn_testar_alarme.configure(
                text="🔔  Testar alarme", command=self._testar_alarme,
            )
