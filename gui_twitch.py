# gui_twitch.py
#
# Tela "Ação Twitch": configura e liga a ação automática na tela.
# Mixin herdado pelo App. Usa os mesmos helpers de tema e navegação
# das outras telas, e não toca em perfis nem em eventos de jogo.
#
# A imagem do baú é calibrada com o mesmo fluxo da Calibração: escolher o
# monitor, capturar a tela, dar zoom, arrastar o retângulo e salvar.

import os
import threading
import tkinter as tk

import customtkinter as ctk
from PIL import ImageTk

import acao_twitch as at
import calibracao
import theme

SEGUNDOS_CONTAGEM = 3
CANVAS_LARGURA = 520
CANVAS_ALTURA = 300


class TelaTwitchMixin:

    # ------------------------------------------------------------------
    # Construção
    # ------------------------------------------------------------------
    def _construir_tela_twitch(self, tela):
        self._twitch_cfg = at.carregar_config()
        self._twitch_vigia = None
        self._twitch_ocupado = False

        # Estado da calibração do baú (mesmo papel do da Calibração)
        self._tw_monitores = []
        self._tw_img = None
        self._tw_monitor = None
        self._tw_zoom = 1.0
        self._tw_escala = 1.0
        self._tw_photo = None
        self._tw_rect_inicio = None
        self._tw_rect_id = None
        self._tw_recorte = None

        self._cabecalho_com_voltar(
            tela, "AÇÃO TWITCH",
            ao_voltar=lambda: self._mostrar_tela(self.tela_configuracoes),
        )

        conteudo = ctk.CTkScrollableFrame(tela, fg_color=theme.BG_APP, corner_radius=0)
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

        # 1. Calibração do baú
        card1 = self._twitch_card(conteudo, "1. Imagem do baú")
        ctk.CTkLabel(
            card1,
            text="Escolha o monitor, capture a tela e arraste um retângulo sobre o baú.",
            font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
            wraplength=420, justify="left",
        ).pack(padx=16, anchor="w")

        self._tw_lbl_area = ctk.CTkLabel(
            card1, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
        )
        self._tw_lbl_area.pack(padx=16, pady=(6, 0), anchor="w")

        linha_monitor = ctk.CTkFrame(card1, fg_color="transparent")
        linha_monitor.pack(padx=16, pady=(8, 0), fill="x")
        self._tw_var_monitor = ctk.StringVar(value="")
        self._tw_menu_monitor = ctk.CTkOptionMenu(
            linha_monitor, variable=self._tw_var_monitor, values=[""], width=260,
        )
        self._tw_menu_monitor.pack(side="left")
        ctk.CTkButton(
            linha_monitor, text="Capturar tela", width=140,
            command=self._tw_capturar,
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13),
            corner_radius=8,
        ).pack(side="left", padx=(8, 0))

        self._tw_canvas = tk.Canvas(
            card1, width=CANVAS_LARGURA, height=CANVAS_ALTURA,
            bg=theme.BG_APP, highlightthickness=0,
        )
        self._tw_canvas.pack(padx=16, pady=(10, 4))
        self._tw_canvas.bind("<ButtonPress-1>", self._tw_pressionar)
        self._tw_canvas.bind("<B1-Motion>", self._tw_arrastar)
        self._tw_canvas.bind("<ButtonRelease-1>", self._tw_soltar)
        self._tw_canvas.bind("<MouseWheel>", self._tw_roda)

        linha_zoom = ctk.CTkFrame(card1, fg_color="transparent")
        linha_zoom.pack(padx=16, fill="x")
        ctk.CTkButton(
            linha_zoom, text="+", width=36, command=lambda: self._tw_ajustar_zoom(1),
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, corner_radius=8,
        ).pack(side="left")
        ctk.CTkButton(
            linha_zoom, text="-", width=36, command=lambda: self._tw_ajustar_zoom(-1),
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, corner_radius=8,
        ).pack(side="left", padx=(6, 0))
        self._tw_lbl_zoom = ctk.CTkLabel(
            linha_zoom, text="Zoom: 100%", font=theme.font_corpo(12),
            text_color=theme.TEXT_MUTED,
        )
        self._tw_lbl_zoom.pack(side="left", padx=(12, 0))

        self._tw_btn_salvar = ctk.CTkButton(
            card1, text="Salvar baú", width=260, state="disabled",
            command=self._tw_salvar_recorte,
            fg_color=theme.ORANGE, hover_color=theme.ORANGE_HOVER,
            text_color=theme.ORANGE_TEXT_ON, font=theme.font_corpo_bold(13),
            corner_radius=8,
        )
        self._tw_btn_salvar.pack(padx=16, pady=(10, 14))

        self._tw_monitores_rotulos()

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
            self._tw_lbl_area.configure(
                text=f"Área de busca salva ({r['width']}×{r['height']} px)",
                text_color=theme.GREEN_OK,
            )
        else:
            self._tw_lbl_area.configure(text="Baú não calibrado", text_color=theme.TEXT_MUTED)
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
    # Calibração do baú (mesmo fluxo da Calibração)
    # ------------------------------------------------------------------
    def _tw_monitores_rotulos(self):
        self._tw_monitores = calibracao.listar_monitores()
        if self._tw_monitores:
            rotulos = [m["rotulo"] for m in self._tw_monitores]
            self._tw_menu_monitor.configure(values=rotulos)
            self._tw_var_monitor.set(rotulos[0])
        else:
            self._tw_menu_monitor.configure(values=["Nenhum monitor encontrado"])
            self._tw_var_monitor.set("Nenhum monitor encontrado")

    def _tw_capturar(self):
        escolha = self._tw_var_monitor.get()
        info = next((m for m in self._tw_monitores if m["rotulo"] == escolha), None)
        if info is None:
            self._twitch_mostrar_msg("Nenhum monitor disponível.", theme.RED_DANGER)
            return
        try:
            img, monitor = calibracao.capturar_monitor(info["indice"])
        except Exception as erro:
            self._twitch_mostrar_msg(f"Falha ao capturar a tela: {erro}", theme.RED_DANGER)
            return

        self._tw_img = img
        self._tw_monitor = monitor
        self._tw_zoom = 1.0
        self._tw_recorte = None
        self._tw_rect_id = None
        self._tw_btn_salvar.configure(state="disabled")
        self._tw_redesenhar()
        self._twitch_mostrar_msg("Arraste um retângulo sobre o baú.")

    def _tw_redesenhar(self, foco=None):
        if self._tw_img is None:
            return
        base = min(
            CANVAS_LARGURA / self._tw_img.width,
            CANVAS_ALTURA / self._tw_img.height,
            1.0,
        )
        escala = base * self._tw_zoom
        largura = max(1, int(self._tw_img.width * escala))
        altura = max(1, int(self._tw_img.height * escala))
        self._tw_escala = escala
        self._tw_photo = ImageTk.PhotoImage(self._tw_img.resize((largura, altura)))

        canvas = self._tw_canvas
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=self._tw_photo)
        canvas.configure(scrollregion=(0, 0, largura, altura))

        if foco is not None:
            vis_w = max(1, canvas.winfo_width())
            vis_h = max(1, canvas.winfo_height())
            x_max = max(1, largura - vis_w)
            y_max = max(1, altura - vis_h)
            canvas.xview_moveto(max(0.0, min(1.0, (foco[0] - vis_w / 2) / x_max)))
            canvas.yview_moveto(max(0.0, min(1.0, (foco[1] - vis_h / 2) / y_max)))
        else:
            canvas.xview_moveto(0)
            canvas.yview_moveto(0)

        self._tw_lbl_zoom.configure(text=f"Zoom: {self._tw_zoom * 100:.0f}%")

    def _tw_ajustar_zoom(self, passo, foco=None):
        if self._tw_img is None:
            return
        if passo > 0:
            self._tw_zoom = min(5.0, self._tw_zoom * 1.25)
        else:
            self._tw_zoom = max(1.0, self._tw_zoom / 1.25)
        if foco is None:
            foco = (
                self._tw_canvas.canvasx(self._tw_canvas.winfo_width() / 2),
                self._tw_canvas.canvasy(self._tw_canvas.winfo_height() / 2),
            )
        self._tw_redesenhar(foco)

    def _tw_roda(self, event):
        if self._tw_img is None:
            return "break"
        foco = (self._tw_canvas.canvasx(event.x), self._tw_canvas.canvasy(event.y))
        self._tw_ajustar_zoom(1 if getattr(event, "delta", 0) > 0 else -1, foco=foco)
        return "break"

    def _tw_pressionar(self, event):
        if self._tw_img is None:
            return
        x = self._tw_canvas.canvasx(event.x)
        y = self._tw_canvas.canvasy(event.y)
        self._tw_rect_inicio = (x, y)
        if self._tw_rect_id is not None:
            self._tw_canvas.delete(self._tw_rect_id)
        self._tw_rect_id = self._tw_canvas.create_rectangle(
            x, y, x, y, outline=theme.ORANGE, width=2,
        )

    def _tw_arrastar(self, event):
        if self._tw_rect_id is None or self._tw_rect_inicio is None:
            return
        x0, y0 = self._tw_rect_inicio
        x1 = self._tw_canvas.canvasx(event.x)
        y1 = self._tw_canvas.canvasy(event.y)
        self._tw_canvas.coords(self._tw_rect_id, x0, y0, x1, y1)

    def _tw_soltar(self, event):
        if self._tw_rect_inicio is None:
            return
        x0, y0 = self._tw_rect_inicio
        x1 = self._tw_canvas.canvasx(event.x)
        y1 = self._tw_canvas.canvasy(event.y)
        left, right = sorted((x0, x1))
        top, bottom = sorted((y0, y1))
        if right - left < 5 or bottom - top < 5:
            self._tw_recorte = None
            self._tw_btn_salvar.configure(state="disabled")
            return
        self._tw_recorte = (left, top, right - left, bottom - top)
        self._tw_btn_salvar.configure(state="normal")
        self._twitch_mostrar_msg("Recorte pronto. Clique em Salvar baú.")

    def _tw_salvar_recorte(self):
        if self._tw_img is None or self._tw_recorte is None:
            return

        left, top, largura, altura = self._tw_recorte
        escala = self._tw_escala
        # Volta da escala de exibição para a escala real 1:1 da captura.
        l = int(left / escala)
        t = int(top / escala)
        lw = max(1, int(largura / escala))
        lh = max(1, int(altura / escala))

        recorte_img = self._tw_img.crop((l, t, l + lw, t + lh))
        # Coordenadas absolutas de tela, como na calibração de perfis.
        bau = {
            "left": self._tw_monitor["left"] + l,
            "top": self._tw_monitor["top"] + t,
            "width": lw,
            "height": lh,
        }

        try:
            os.makedirs(os.path.dirname(at.caminho_template()), exist_ok=True)
            recorte_img.save(at.caminho_template())
        except OSError as erro:
            self._twitch_mostrar_msg(f"Falha ao salvar o baú: {erro}", theme.RED_DANGER)
            return

        self._twitch_cfg["regiao"] = at.regiao_de_busca(bau)
        self._twitch_salvar()

        # Se a ação já estava vigiando, ela usa o novo baú a partir de agora.
        if self._twitch_vigia is not None:
            self._twitch_iniciar_vigia()
        self._twitch_mostrar_msg(f"Baú salvo ({lw}×{lh} px).", theme.GREEN_OK)

    # ------------------------------------------------------------------
    # Clique, mensagem, ligar e testar
    # ------------------------------------------------------------------
    def _twitch_contagem(self, segundos, mensagem, ao_fim):
        """Mostra a contagem sem travar a janela e chama ao_fim no zero."""
        if segundos == 0:
            ao_fim()
            return
        self._twitch_mostrar_msg(f"{mensagem} em {segundos}…")
        self.after(1000, lambda: self._twitch_contagem(segundos - 1, mensagem, ao_fim))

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
                    "Calibre o baú e marque o ponto de clique antes de ligar.",
                    theme.RED_DANGER,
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