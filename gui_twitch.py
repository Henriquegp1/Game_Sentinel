# gui_twitch.py
#
# Tela "Ação do evento": edita a ação executada quando o evento ativo do
# perfil atual é detectado. A imagem é calibrada na tela de Calibração,
# como em qualquer perfil, e o limiar de confiança é o do próprio evento.
# Mixin herdado pelo App.

import threading

import customtkinter as ctk

import acao_twitch as at
import calibracao
import perfis
import theme

SEGUNDOS_CONTAGEM = 3
TEXTO_PADRAO = "!abrir"


class TelaTwitchMixin:

    def _construir_tela_twitch(self, tela):
        self._acao_ocupado = False

        self._cabecalho_com_voltar(
            tela, "AÇÃO DO EVENTO",
            ao_voltar=lambda: self._mostrar_tela(self.tela_configuracoes),
        )

        conteudo = ctk.CTkScrollableFrame(tela, fg_color=theme.BG_APP, corner_radius=0)
        conteudo.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        self._acao_lbl_contexto = ctk.CTkLabel(
            conteudo, text="", font=theme.font_corpo_bold(13),
            text_color=theme.TEXT_PRIMARY, wraplength=420, justify="left",
        )
        self._acao_lbl_contexto.pack(anchor="w", pady=(4, 12))

        # 1. Imagem (calibração do próprio evento)
        card1 = self._acao_card(conteudo, "1. Imagem do evento")
        self._acao_lbl_imagem = ctk.CTkLabel(
            card1, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
        )
        self._acao_lbl_imagem.pack(padx=16, anchor="w")
        ctk.CTkLabel(
            card1,
            text="A imagem é calibrada na tela de Calibração, igual aos outros perfis.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=420, justify="left",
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

        # 2. Ponto de clique
        card2 = self._acao_card(conteudo, "2. Onde clicar")
        self._acao_lbl_clique = ctk.CTkLabel(
            card2, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
        )
        self._acao_lbl_clique.pack(padx=16, anchor="w")
        ctk.CTkButton(
            card2, text="Marcar ponto de clique", width=260,
            command=self._acao_marcar_clique,
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(8, 14))

        # 3. Mensagem
        card3 = self._acao_card(conteudo, "3. Mensagem")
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

        # 4. Modo
        card4 = self._acao_card(conteudo, "4. Quando detectar")
        self._acao_var_ativa = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(
            card4, text="Executar esta ação (em vez de notificar o celular)",
            variable=self._acao_var_ativa, command=self._acao_alternar,
            font=theme.font_corpo_bold(13), text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w", pady=(0, 6))
        ctk.CTkLabel(
            card4,
            text="Desligado, o evento continua tocando o alarme no celular.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=420, justify="left",
        ).pack(padx=16, anchor="w", pady=(0, 14))

        # 5. Teste
        card5 = self._acao_card(conteudo, "5. Testar")
        ctk.CTkButton(
            card5, text="Testar agora (envia em 3 s)", width=260,
            command=self._acao_testar,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(0, 6))
        ctk.CTkLabel(
            card5,
            text="Após a contagem, o teste envia a mensagem na janela que estiver "
                 "ativa. Deixe a janela de destino em primeiro plano antes.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=420, justify="left",
        ).pack(padx=16, pady=(0, 14), anchor="w")

        self._acao_msg = ctk.CTkLabel(
            conteudo, text="", font=theme.font_corpo_bold(12),
            text_color=theme.YELLOW_ALERT, wraplength=420, justify="left",
        )
        self._acao_msg.pack(anchor="w", pady=(12, 0))
        # Reavalia o modo depois que a janela principal estiver montada.
        self.after(600, self._aplicar_modo_acao)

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
    # Estado
    # ------------------------------------------------------------------
    def _acao_carregar(self) -> dict:
        acao = perfis.carregar_acao_evento(self._perfil_ativo, self._evento_ativo)
        return acao or {"ativa": False, "clique": None, "texto": TEXTO_PADRAO}

    def _acao_salvar(self, acao: dict) -> None:
        perfis.salvar_acao_evento(self._perfil_ativo, self._evento_ativo, acao)

    def _acao_preparar(self):
        """Chamado toda vez que a tela abre: mostra o estado do evento atual."""
        self._acao_lbl_contexto.configure(
            text=f"Perfil: {self._perfil_ativo}   ·   Evento: {self._evento_ativo}",
        )
        acao = self._acao_carregar()
        self._acao_var_texto.set(acao["texto"])
        self._acao_var_ativa.set(bool(acao["ativa"]))

        if calibracao.existe_calibracao_salva(self._perfil_ativo, self._evento_ativo):
            self._acao_lbl_imagem.configure(text="Imagem calibrada", text_color=theme.GREEN_OK)
        else:
            self._acao_lbl_imagem.configure(
                text="Imagem não calibrada: calibre antes de usar a ação",
                text_color=theme.YELLOW_ALERT,
            )

        if acao["clique"] is not None:
            x, y = acao["clique"]
            self._acao_lbl_clique.configure(
                text=f"Ponto marcado em ({x}, {y})", text_color=theme.GREEN_OK,
            )
        else:
            self._acao_lbl_clique.configure(text="Não marcado", text_color=theme.TEXT_MUTED)

        self._acao_msg.configure(text="")

    def _acao_mostrar_msg(self, texto, cor=None):
        self._acao_msg.configure(text=texto, text_color=cor or theme.YELLOW_ALERT)

    def _acao_aviso_reinicio(self):
        if self._monitor is not None:
            self._acao_mostrar_msg(
                "Pare e inicie a captura para aplicar a mudança.", theme.YELLOW_ALERT,
            )

    # ------------------------------------------------------------------
    # Ações da tela
    # ------------------------------------------------------------------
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
        self._acao_lbl_clique.configure(
            text=f"Ponto marcado em ({x}, {y})", text_color=theme.GREEN_OK,
        )
        self._acao_mostrar_msg(f"Ponto de clique marcado em ({x}, {y}).", theme.GREEN_OK)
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

    def _acao_alternar(self):
        ligar = bool(self._acao_var_ativa.get())
        acao = self._acao_carregar()
        if ligar and not at.acao_ativa({**acao, "ativa": True}):
            self._acao_var_ativa.set(False)
            self._acao_mostrar_msg(
                "Marque o ponto de clique e salve a mensagem antes de ligar.",
                theme.RED_DANGER,
            )
            return
        acao["ativa"] = ligar
        self._acao_salvar(acao)
        self._acao_mostrar_msg(
            "Ação ligada para este evento." if ligar
            else "Ação desligada: o evento volta a notificar o celular.",
            theme.GREEN_OK if ligar else theme.YELLOW_ALERT,
        )
        self._acao_aviso_reinicio()
        self._aplicar_modo_acao()

    def _aplicar_modo_acao(self):
        """Com a ação do evento ativa, a tela principal esconde a parte do
        celular (IP, QR, tokens) e o botão de teste envia a mensagem."""
        if not hasattr(self, "btn_testar_alarme"):
            return
        acao = perfis.carregar_acao_evento(self._perfil_ativo, self._evento_ativo)
        if at.acao_ativa(acao):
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

    def _acao_testar(self):
        if self._acao_ocupado:
            return
        acao = self._acao_carregar()
        try:
            at.montar_passos(acao["clique"], acao["texto"])
        except ValueError as erro:
            self._acao_mostrar_msg(str(erro), theme.RED_DANGER)
            return
        self._acao_ocupado = True
        self.after(300, lambda: self._acao_contagem(
            SEGUNDOS_CONTAGEM, "Clique na janela de destino agora. Enviando em",
            self._acao_executar_teste,
        ))

    def _acao_executar_teste(self):
        acao = self._acao_carregar()
        passos = at.montar_passos(acao["clique"], acao["texto"])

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

