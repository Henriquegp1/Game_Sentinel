# gui_twitch.py
#
# Tela "Ação Twitch": configura e liga a ação automática na tela.
# Mixin herdado pelo App. Usa os mesmos helpers de tema e navegação
# das outras telas, e não toca em perfis nem em eventos de jogo.

import os
import threading

import customtkinter as ctk

import acao_twitch as at
import theme

SEGUNDOS_CONTAGEM = 3


class TelaTwitchMixin:

    # ------------------------------------------------------------------
    # Construção
    # ------------------------------------------------------------------
    def _construir_tela_twitch(self, tela):
        self._twitch_cfg = at.carregar_config()
        self._twitch_vigia = None
        self._twitch_p1 = None
        self._twitch_ocupado = False

        self._cabecalho_com_voltar(
            tela, "AÇÃO TWITCH",
            ao_voltar=lambda: self._mostrar_tela(self.tela_configuracoes),
        )

        conteudo = ctk.CTkFrame(tela, fg_color=theme.BG_APP, corner_radius=0)
        conteudo.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        ctk.CTkLabel(
            conteudo,
            text=(
                "Quando a imagem marcada aparecer na tela, o app clica no ponto "
                "escolhido, digita a mensagem e pressiona Enter. Funciona em "
                "qualquer aplicativo que estiver na frente."
            ),
            font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
            wraplength=420, justify="left",
        ).pack(anchor="w", pady=(4, 12))

        # 1. Área do baú
        card1 = self._twitch_card(conteudo, "1. Imagem do baú")
        self._twitch_lbl_bau = ctk.CTkLabel(
            card1, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
        )
        self._twitch_lbl_bau.pack(padx=16, anchor="w")
        ctk.CTkButton(
            card1, text="Marcar baú (2 cantos)", width=260,
            command=self._twitch_marcar_bau,
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(8, 14))

        # 2. Ponto de clique
        card2 = self._twitch_card(conteudo, "2. Onde clicar")
        self._twitch_lbl_clique = ctk.CTkLabel(
            card2, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
        )
        self._twitch_lbl_clique.pack(padx=16, anchor="w")
        ctk.CTkButton(
            card2, text="Marcar ponto de clique", width=260,
            command=self._twitch_marcar_clique,
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(8, 14))

        # 3. Mensagem
        card3 = self._twitch_card(conteudo, "3. Mensagem")
        self._twitch_var_texto = ctk.StringVar(value=self._twitch_cfg["texto"])
        ctk.CTkEntry(
            card3, textvariable=self._twitch_var_texto, width=260,
            font=theme.font_corpo(13),
        ).pack(padx=16, anchor="w")
        ctk.CTkButton(
            card3, text="Salvar mensagem", width=260,
            command=self._twitch_salvar_texto,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(8, 4))
        ctk.CTkLabel(
            card3, text="O Enter é sempre pressionado depois da mensagem.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
        ).pack(padx=16, pady=(0, 14), anchor="w")

        # 4. Ligar
        card4 = self._twitch_card(conteudo, "4. Ativação")
        self._twitch_var_ativo = ctk.BooleanVar(value=self._twitch_cfg["ativo"])
        ctk.CTkSwitch(
            card4, text="Ação automática ligada", variable=self._twitch_var_ativo,
            command=self._twitch_alternar,
            font=theme.font_corpo_bold(13), text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w", pady=(0, 8))
        ctk.CTkButton(
            card4, text="Testar agora (envia em 3 s)", width=260,
            command=self._twitch_testar,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(padx=16, pady=(0, 6))
        ctk.CTkLabel(
            card4,
            text="O teste envia a mensagem na janela que estiver ativa após a contagem.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=420, justify="left",
        ).pack(padx=16, pady=(0, 14), anchor="w")

        self._twitch_msg = ctk.CTkLabel(
            conteudo, text="", font=theme.font_corpo_bold(12),
            text_color=theme.YELLOW_ALERT, wraplength=420, justify="left",
        )
        self._twitch_msg.pack(anchor="w", pady=(12, 0))

        self._twitch_atualizar_status()

        # Se a ação estava ligada da última vez, religa ao abrir o app.
        self.after(2500, self._twitch_iniciar_se_ativo)

    def _twitch_card(self, parent, titulo):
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
    # Estado visível
    # ------------------------------------------------------------------
    def _twitch_atualizar_status(self):
        cfg = self._twitch_cfg
        if cfg["regiao"] is not None and os.path.exists(at.caminho_template()):
            r = cfg["regiao"]
            self._twitch_lbl_bau.configure(
                text=f"Área de busca marcada ({r['width']}×{r['height']} px)",
                text_color=theme.GREEN_OK,
            )
        else:
            self._twitch_lbl_bau.configure(
                text="Não marcada", text_color=theme.TEXT_MUTED,
            )

        if cfg["clique"] is not None:
            x, y = cfg["clique"]
            self._twitch_lbl_clique.configure(
                text=f"Ponto marcado em ({x}, {y})", text_color=theme.GREEN_OK,
            )
        else:
            self._twitch_lbl_clique.configure(
                text="Não marcado", text_color=theme.TEXT_MUTED,
            )

    def _twitch_mostrar_msg(self, texto, cor=None):
        self._twitch_msg.configure(text=texto, text_color=cor or theme.YELLOW_ALERT)

    def _twitch_salvar(self):
        at.salvar_config(self._twitch_cfg)
        self._twitch_atualizar_status()

    # ------------------------------------------------------------------
    # Captura com mouse: contagem regressiva e leitura do cursor
    # ------------------------------------------------------------------
    def _twitch_contagem(self, segundos, mensagem, ao_fim):
        """Mostra a contagem sem travar a janela e chama ao_fim no zero."""
        if segundos == 0:
            ao_fim()
            return
        self._twitch_mostrar_msg(f"{mensagem} em {segundos}…")
        self.after(1000, lambda: self._twitch_contagem(segundos - 1, mensagem, ao_fim))

    def _twitch_marcar_bau(self):
        if self._twitch_ocupado:
            return
        self._twitch_ocupado = True
        self._twitch_mostrar_msg(
            "Mova o mouse para o canto SUPERIOR ESQUERDO do baú e espere."
        )
        self.after(300, lambda: self._twitch_contagem(
            SEGUNDOS_CONTAGEM, "Lendo o canto superior esquerdo", self._twitch_canto_1,
        ))

    def _twitch_canto_1(self):
        self._twitch_p1 = at.posicao_cursor()
        self._twitch_contagem(
            SEGUNDOS_CONTAGEM,
            "Agora mova para o canto INFERIOR DIREITO do baú. Lendo",
            self._twitch_canto_2,
        )

    def _twitch_canto_2(self):
        p2 = at.posicao_cursor()
        self._twitch_ocupado = False
        bau = at.retangulo_de_cantos(self._twitch_p1, p2)
        if bau["width"] < 8 or bau["height"] < 8:
            self._twitch_mostrar_msg(
                "Área muito pequena. Marque o baú inteiro.", theme.RED_DANGER,
            )
            return
        try:
            at.salvar_template_bau(bau, at.caminho_template())
        except Exception as erro:
            self._twitch_mostrar_msg(f"Falha ao capturar o baú: {erro}", theme.RED_DANGER)
            return
        self._twitch_cfg["regiao"] = at.regiao_de_busca(bau)
        self._twitch_salvar()
        self._twitch_mostrar_msg("Baú marcado.", theme.GREEN_OK)

    def _twitch_marcar_clique(self):
        if self._twitch_ocupado:
            return
        self._twitch_ocupado = True
        self._twitch_mostrar_msg("Posicione o mouse onde o app deve clicar e espere.")
        self.after(300, lambda: self._twitch_contagem(
            SEGUNDOS_CONTAGEM, "Lendo o ponto de clique", self._twitch_ler_clique,
        ))

    def _twitch_ler_clique(self):
        self._twitch_ocupado = False
        self._twitch_cfg["clique"] = list(at.posicao_cursor())
        self._twitch_salvar()
        x, y = self._twitch_cfg["clique"]
        self._twitch_mostrar_msg(f"Ponto de clique marcado em ({x}, {y}).", theme.GREEN_OK)

    # ------------------------------------------------------------------
    # Mensagem, ligar e testar
    # ------------------------------------------------------------------
    def _twitch_salvar_texto(self):
        texto = self._twitch_var_texto.get()
        if not texto.strip():
            self._twitch_mostrar_msg("A mensagem não pode ficar vazia.", theme.RED_DANGER)
            return
        self._twitch_cfg["texto"] = texto
        self._twitch_salvar()
        self._twitch_mostrar_msg("Mensagem salva.", theme.GREEN_OK)

    def _twitch_alternar(self):
        ligar = bool(self._twitch_var_ativo.get())
        if ligar:
            if not at.configuracao_completa(self._twitch_cfg):
                self._twitch_var_ativo.set(False)
                self._twitch_mostrar_msg(
                    "Marque o baú e o ponto de clique antes de ligar.", theme.RED_DANGER,
                )
                return
            self._twitch_cfg["ativo"] = True
            self._twitch_salvar()
            self._twitch_iniciar_vigia()
        else:
            self._twitch_cfg["ativo"] = False
            self._twitch_salvar()
            self._parar_twitch()
            self._twitch_mostrar_msg("Ação automática desligada.")

    def _twitch_iniciar_se_ativo(self):
        if self._twitch_cfg.get("ativo") and at.configuracao_completa(self._twitch_cfg):
            self._twitch_iniciar_vigia()
            self._twitch_var_ativo.set(True)

    def _twitch_iniciar_vigia(self):
        self._parar_twitch()
        try:
            self._twitch_vigia = at.VigiaTwitch(
                self._twitch_cfg,
                at.caminho_template(),
                on_disparo=self._twitch_ao_disparar,
            )
            self._twitch_vigia.iniciar()
        except Exception as erro:
            self._twitch_vigia = None
            self._twitch_var_ativo.set(False)
            self._twitch_mostrar_msg(f"Não consegui iniciar o vigia: {erro}", theme.RED_DANGER)
            return
        self._twitch_mostrar_msg("Ação automática ligada e vigiando a tela.", theme.GREEN_OK)

    def _parar_twitch(self):
        if self._twitch_vigia is not None:
            self._twitch_vigia.parar()
            self._twitch_vigia = None

    def _twitch_ao_disparar(self, sucesso: bool):
        # Chamado da thread do vigia: volta para a thread da GUI.
        def atualizar():
            if sucesso:
                self._twitch_mostrar_msg("Imagem detectada: mensagem enviada.", theme.GREEN_OK)
            else:
                self._twitch_mostrar_msg("Imagem detectada, mas o envio falhou.", theme.RED_DANGER)
        self.after(0, atualizar)

    def _twitch_testar(self):
        if self._twitch_ocupado:
            return
        try:
            at.montar_passos(self._twitch_cfg["clique"], self._twitch_cfg["texto"])
        except ValueError as erro:
            self._twitch_mostrar_msg(str(erro), theme.RED_DANGER)
            return
        self._twitch_ocupado = True
        self.after(300, lambda: self._twitch_contagem(
            SEGUNDOS_CONTAGEM, "Clique na janela de destino agora. Enviando em",
            self._twitch_executar_teste,
        ))

    def _twitch_executar_teste(self):
        passos = at.montar_passos(self._twitch_cfg["clique"], self._twitch_cfg["texto"])

        def rodar():
            try:
                at.executar_passos(passos)
                resultado = ("Teste enviado.", theme.GREEN_OK)
            except Exception as erro:
                resultado = (f"Falha no teste: {erro}", theme.RED_DANGER)
            self.after(0, lambda: self._twitch_finalizar_teste(*resultado))

        threading.Thread(target=rodar, daemon=True).start()

    def _twitch_finalizar_teste(self, texto, cor):
        self._twitch_ocupado = False
        self._twitch_mostrar_msg(texto, cor)
