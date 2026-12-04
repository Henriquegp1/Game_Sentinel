# gui_twitch.py
#
# Tela "Ação do evento": edita a ação de cada evento do perfil.
#
# Um evento tem: imagem (calibrada no próprio evento), uma lista de cliques
# (opcional), uma mensagem (opcional), o modo (uma vez ou periódica), a
# variação e o tempo de espera. Cliques e mensagem podem ser ligados ou
# desligados. Um evento sem cliques próprios usa os do primeiro evento.

import threading
import tkinter as tk
from tkinter import messagebox, simpledialog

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
COR_EDICAO = "#1E4D2B"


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
        self._acao_conteudo = conteudo

        self._acao_lbl_contexto = ctk.CTkLabel(
            conteudo, text="", font=theme.font_corpo_bold(13),
            text_color=theme.TEXT_PRIMARY, wraplength=360, justify="left",
        )
        self._acao_lbl_contexto.pack(anchor="w", pady=(4, 12))

        # 1. Eventos do perfil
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
            card0, text="+ Novo evento", width=260, command=self._acao_novo_evento,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        ).pack(padx=16, pady=(4, 14))

        # 2. Evento em edição (nome)
        card1 = self._acao_card(conteudo, "2. Evento em edição")
        self._acao_lbl_editando = ctk.CTkLabel(
            card1, text="", font=theme.font_corpo_bold(13), text_color=theme.GREEN_OK,
            wraplength=360, justify="left",
        )
        self._acao_lbl_editando.pack(padx=16, anchor="w")
        self._acao_var_nome = ctk.StringVar(value="")
        ctk.CTkEntry(card1, textvariable=self._acao_var_nome, width=260, font=theme.font_corpo(13)).pack(padx=16, anchor="w", pady=(6, 0))
        ctk.CTkButton(
            card1, text="Salvar nome", width=260, command=self._acao_renomear,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        ).pack(padx=16, pady=(8, 14))

        # 3. Disparo: pela imagem, ou começa ao iniciar a captura
        card_disparo = self._acao_card(conteudo, "3. Disparo")
        self._acao_card_disparo = card_disparo
        self._acao_var_usar_imagem = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card_disparo, text="Disparar quando a imagem aparecer",
            variable=self._acao_var_usar_imagem, command=self._acao_alternar_imagem,
            font=theme.font_corpo_bold(13), text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w")
        ctk.CTkLabel(
            card_disparo,
            text="Desligado: o evento começa sozinho quando você inicia a captura. "
                 "Use para sequências de cliques que se repetem, sem depender de imagem.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(4, 14))

        # 4. Imagem do evento
        card2 = self._acao_card(conteudo, "4. Imagem do evento")
        self._acao_card_imagem = card2
        self._acao_lbl_imagem = ctk.CTkLabel(
            card2, text="", font=theme.font_corpo(12), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        )
        self._acao_lbl_imagem.pack(padx=16, anchor="w")
        ctk.CTkButton(
            card2, text="Abrir calibração", width=260,
            command=lambda: self._mostrar_tela(self.tela_calibracao, ao_entrar=self._preparar_tela_calibracao),
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        ).pack(padx=16, pady=(8, 14))

        # 4. Cliques
        card3 = self._acao_card(conteudo, "5. Cliques")
        self._acao_var_usar_cliques = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card3, text="Executar cliques", variable=self._acao_var_usar_cliques,
            command=self._acao_alternar_cliques, font=theme.font_corpo_bold(13),
            text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w")
        self._acao_lbl_cliques = ctk.CTkLabel(
            card3, text="", font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        )
        self._acao_lbl_cliques.pack(padx=16, anchor="w", pady=(4, 6))
        self._acao_lista_cliques = ctk.CTkFrame(card3, fg_color="transparent")
        self._acao_lista_cliques.pack(padx=16, fill="x")
        self._acao_btn_add_clique = ctk.CTkButton(
            card3, text="+ Adicionar clique", width=260, command=self._acao_adicionar_clique,
            fg_color=theme.BLUE, hover_color=theme.BLUE_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        )
        self._acao_btn_add_clique.pack(padx=16, pady=(8, 4))
        ctk.CTkLabel(
            card3, text="Cada clique é feito na ordem da lista, com 0,25 s entre eles.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(0, 14))

        # 5. Mensagem
        card4 = self._acao_card(conteudo, "6. Mensagem")
        self._acao_var_usar_msg = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card4, text="Enviar mensagem", variable=self._acao_var_usar_msg,
            command=self._acao_alternar_mensagem, font=theme.font_corpo_bold(13),
            text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w")
        self._acao_var_texto = ctk.StringVar(value="")
        self._acao_entrada_msg = ctk.CTkEntry(card4, textvariable=self._acao_var_texto, width=260, font=theme.font_corpo(13))
        self._acao_entrada_msg.pack(padx=16, anchor="w", pady=(6, 0))
        ctk.CTkButton(
            card4, text="Salvar mensagem", width=260, command=self._acao_salvar_texto,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        ).pack(padx=16, pady=(8, 4))
        ctk.CTkLabel(
            card4, text="O Enter é sempre pressionado depois da mensagem.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
        ).pack(padx=16, pady=(0, 14), anchor="w")

        # 6. Quando detectar
        card5 = self._acao_card(conteudo, "7. Quando detectar")
        self._acao_var_tipo = ctk.StringVar(value="Uma vez")
        ctk.CTkOptionMenu(
            card5, variable=self._acao_var_tipo, values=["Uma vez", "Loop"], width=260,
            command=lambda _: self._acao_atualizar_descricao_tipo(),
            fg_color=theme.BG_APP, button_color=theme.GRAY_BTN,
            button_hover_color=theme.GRAY_BTN_HOVER, text_color=theme.TEXT_PRIMARY,
            font=theme.font_corpo(13),
        ).pack(padx=16, anchor="w", pady=(4, 4))
        self._acao_lbl_tipo = ctk.CTkLabel(
            card5, text="", font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        )
        self._acao_lbl_tipo.pack(padx=16, anchor="w", pady=(0, 10))

        self._acao_frame_periodica = ctk.CTkFrame(card5, fg_color="transparent")
        self._acao_var_repeticoes = ctk.StringVar(value="1")
        self._acao_var_intervalo_loop = ctk.StringVar(value="1")
        self._acao_var_unidade_loop = ctk.StringVar(value="minutos")
        self._acao_bloco_campo(
            self._acao_frame_periodica, "Repetir quantas vezes", self._acao_var_repeticoes,
            "Quantas vezes repetir depois da primeira execução. 1 = faz duas vezes no total. "
            "0 = repete sem parar, até você desligar o evento.",
        )
        ctk.CTkLabel(
            self._acao_frame_periodica, text="Intervalo entre repetições",
            font=theme.font_corpo_bold(12), text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w", pady=(6, 2))
        linha_intervalo = ctk.CTkFrame(self._acao_frame_periodica, fg_color="transparent")
        linha_intervalo.pack(padx=16, anchor="w")
        ctk.CTkEntry(linha_intervalo, textvariable=self._acao_var_intervalo_loop, width=120).pack(side="left")
        ctk.CTkOptionMenu(
            linha_intervalo, variable=self._acao_var_unidade_loop, values=["minutos", "segundos"],
            width=120, fg_color=theme.BG_APP, button_color=theme.GRAY_BTN,
            button_hover_color=theme.GRAY_BTN_HOVER, text_color=theme.TEXT_PRIMARY,
            font=theme.font_corpo(13),
        ).pack(side="left", padx=(8, 0))
        ctk.CTkLabel(
            self._acao_frame_periodica,
            text="Tempo entre o fim de uma execução e o início da próxima. "
                 "Ex.: 40 minutos = repete a ação a cada 40 minutos.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED, wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(2, 4))

        ctk.CTkLabel(
            card5, text="Variação", font=theme.font_corpo_bold(12), text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w", pady=(12, 0))
        ctk.CTkLabel(
            card5, text="Controla quando o evento executa, mesmo que a imagem apareça várias vezes.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED, wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(2, 8))
        self._acao_var_a_cada = ctk.StringVar(value="1")
        self._acao_var_intervalo_min = ctk.StringVar(value="0")
        self._acao_frame_a_cada = ctk.CTkFrame(card5, fg_color="transparent")
        self._acao_frame_a_cada.pack(fill="x")
        self._acao_bloco_campo(
            self._acao_frame_a_cada, "Executar a cada N aparições da imagem", self._acao_var_a_cada,
            "Quantas vezes a imagem precisa aparecer para o evento executar. "
            "1 = executa em toda aparição. 2 = executa só na 1ª, 3ª, 5ª... aparição. "
            "3 = executa na 1ª, 4ª, 7ª... As aparições que não executam continuam sendo contadas.",
        )
        self._acao_frame_intervalo_min = ctk.CTkFrame(card5, fg_color="transparent")
        self._acao_frame_intervalo_min.pack(fill="x")
        self._acao_bloco_campo(
            self._acao_frame_intervalo_min, "Intervalo mínimo entre execuções (segundos)", self._acao_var_intervalo_min,
            "Tempo mínimo desde a última execução para o evento executar de novo. "
            "Ex.: 600 = nunca executa outra vez antes de 10 minutos. 0 = sem limite de tempo.",
        )
        ctk.CTkButton(
            card5, text="Salvar modo e variação", width=260, command=self._acao_salvar_modo,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        ).pack(padx=16, pady=(12, 14))

        # 7. Tempo de espera
        card6 = self._acao_card(conteudo, "8. Tempo de espera")
        ctk.CTkLabel(
            card6, text="Quanto tempo o evento espera depois que a imagem aparece. "
                        "Útil para dar tempo de uma variação ou de uma animação da tela.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED, wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(0, 6))
        self._acao_var_espera_clique = ctk.StringVar(value="0")
        self._acao_var_espera_mensagem = ctk.StringVar(value="0")
        self._acao_frame_espera_clique = ctk.CTkFrame(card6, fg_color="transparent")
        self._acao_frame_espera_clique.pack(fill="x")
        self._acao_bloco_campo(
            self._acao_frame_espera_clique, "Espera antes do clique (segundos)", self._acao_var_espera_clique,
            "Tempo entre a aparição da imagem e o primeiro clique. Ex.: 5 = clica 5 s depois. 0 = clica logo.",
        )
        self._acao_frame_espera_msg = ctk.CTkFrame(card6, fg_color="transparent")
        self._acao_frame_espera_msg.pack(fill="x")
        self._acao_bloco_campo(
            self._acao_frame_espera_msg, "Espera antes da mensagem (segundos)", self._acao_var_espera_mensagem,
            "Tempo entre os cliques e o envio da primeira mensagem. Ex.: 6 = envia 6 s depois. 0 = envia logo.",
        )
        ctk.CTkButton(
            card6, text="Salvar tempo de espera", width=260, command=self._acao_salvar_espera,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        ).pack(padx=16, pady=(10, 14))

        # 8. Testar
        card7 = self._acao_card(conteudo, "9. Testar")
        ctk.CTkButton(
            card7, text="Testar agora (envia em 3 s)", width=260, command=self._acao_testar,
            fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
            text_color=theme.TEXT_PRIMARY, font=theme.font_corpo_bold(13), corner_radius=8,
        ).pack(padx=16, pady=(0, 6))
        ctk.CTkLabel(
            card7, text="Faz os cliques e envia a mensagem uma vez, na janela ativa após a contagem.",
            font=theme.font_corpo(11), text_color=theme.TEXT_MUTED, wraplength=360, justify="left",
        ).pack(padx=16, pady=(0, 14), anchor="w")

        self._acao_msg = ctk.CTkLabel(
            conteudo, text="", font=theme.font_corpo_bold(12), text_color=theme.YELLOW_ALERT,
            wraplength=360, justify="left",
        )
        self._acao_msg.pack(anchor="w", pady=(12, 0))

        conteudo.bind("<Configure>", self._acao_ajustar_textos)
        self.after(600, self._aplicar_modo_acao)

    def _acao_ajustar_textos(self, event):
        largura = max(180, event.width - 70)
        for rotulo in self._acao_rotulos_com_quebra(self._acao_conteudo):
            rotulo.configure(wraplength=largura)

    def _acao_rotulos_com_quebra(self, pai):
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

    def _acao_card(self, parent, titulo):
        card = ctk.CTkFrame(
            parent, fg_color=theme.BG_CARD, corner_radius=14,
            border_width=1, border_color=theme.BORDER_CARD,
        )
        card.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(
            card, text=titulo, font=theme.font_corpo_bold(13), text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, pady=(14, 8), anchor="w")
        return card

    def _acao_bloco_campo(self, parent, titulo, variavel, explicacao):
        ctk.CTkLabel(
            parent, text=titulo, font=theme.font_corpo_bold(12), text_color=theme.TEXT_PRIMARY,
        ).pack(padx=16, anchor="w", pady=(6, 2))
        ctk.CTkEntry(parent, textvariable=variavel, width=260).pack(padx=16, anchor="w")
        ctk.CTkLabel(
            parent, text=explicacao, font=theme.font_corpo(11), text_color=theme.TEXT_MUTED,
            wraplength=360, justify="left",
        ).pack(padx=16, anchor="w", pady=(2, 4))

    # ------------------------------------------------------------------
    # Dados
    # ------------------------------------------------------------------
    def _acao_de(self, nome_evento: str) -> dict:
        """Ação salva do evento, com os padrões preenchidos."""
        bruta = perfis.carregar_acao_evento(self._perfil_ativo, nome_evento) or {}
        principal = perfis.evento_principal(self._perfil_ativo)
        padrao_texto = TEXTO_PADRAO_PRINCIPAL if nome_evento == principal else TEXTO_PADRAO_OUTROS
        acao = at.normalizar_acao({
            "ativa": bool(bruta.get("ativa", False)),
            "cliques": bruta.get("cliques", []),
            "usar_cliques": bruta.get("usar_cliques", True),
            "usar_mensagem": bruta.get("usar_mensagem", True),
            "usar_imagem": bruta.get("usar_imagem", True),
            "texto": bruta.get("texto") or padrao_texto,
        })
        acao.update({
            "tipo": bruta.get("tipo", "unica"),
            "duracao_s": int(bruta.get("duracao_s", DURACAO_PADRAO)),
            "intervalo_s": int(bruta.get("intervalo_s", INTERVALO_PADRAO)),
            "a_cada_n": int(bruta.get("a_cada_n", 1)),
            "intervalo_minimo_s": int(bruta.get("intervalo_minimo_s", 0)),
            "atraso_clique_s": int(bruta.get("atraso_clique_s", 0)),
            "atraso_mensagem_s": int(bruta.get("atraso_mensagem_s", 0)),
        })
        acao.update({
            "intervalo_loop": int(bruta.get("intervalo_loop", 1)),
            "unidade_loop": bruta.get("unidade_loop", "minutos"),
            "repeticoes": int(bruta.get("repeticoes", 1)),
        })
        return acao

    def _acao_carregar(self) -> dict:
        return self._acao_de(self._evento_ativo)

    def _acao_salvar_de(self, nome_evento: str, acao: dict) -> None:
        perfis.salvar_acao_evento(self._perfil_ativo, nome_evento, acao)

    def _acao_salvar(self, acao: dict) -> None:
        self._acao_salvar_de(self._evento_ativo, acao)

    def _acao_efetiva(self, nome_evento: str) -> dict:
        """Ação que será executada, com cliques herdados se for o caso."""
        return perfis.carregar_acao_efetiva(self._perfil_ativo, nome_evento) or self._acao_de(nome_evento)

    def _acao_mostrar_msg(self, texto, cor=None):
        self._acao_msg.configure(text=texto, text_color=cor or theme.YELLOW_ALERT)

    def _acao_aviso_reinicio(self):
        if self._monitores_eventos or self._controles_eventos:
            self._acao_mostrar_msg("Pare e inicie a captura para aplicar a mudança.", theme.YELLOW_ALERT)

    # ------------------------------------------------------------------
    # Atualização da tela
    # ------------------------------------------------------------------
    def _acao_preparar(self):
        self._acao_lbl_contexto.configure(text=f"Perfil: {self._perfil_ativo}")
        self._acao_lbl_editando.configure(text=f"Editando: {self._evento_ativo}")
        self._acao_var_nome.set(self._evento_ativo)
        self._acao_reconstruir_eventos()

        if calibracao.existe_calibracao_salva(self._perfil_ativo, self._evento_ativo):
            self._acao_lbl_imagem.configure(text="Imagem calibrada", text_color=theme.GREEN_OK)
        else:
            self._acao_lbl_imagem.configure(
                text="Imagem não calibrada: calibre antes de ativar este evento",
                text_color=theme.YELLOW_ALERT,
            )

        acao = self._acao_carregar()
        self._acao_var_usar_imagem.set(acao["usar_imagem"])
        self._aplicar_visibilidade_imagem()
        self._acao_var_usar_cliques.set(acao["usar_cliques"])
        self._acao_var_usar_msg.set(acao["usar_mensagem"])
        self._acao_var_texto.set(acao["texto"])
        if acao["tipo"] == "periodica":
            # Periódica antiga aparece como Loop, com o mesmo intervalo em segundos.
            self._acao_var_tipo.set("Loop")
            self._acao_var_intervalo_loop.set(str(acao["intervalo_s"]))
            self._acao_var_unidade_loop.set("segundos")
            self._acao_var_repeticoes.set(str(max(0, at.envios_periodicos(acao["duracao_s"], acao["intervalo_s"]) - 1)))
        else:
            self._acao_var_tipo.set("Loop" if acao["tipo"] == "loop" else "Uma vez")
            self._acao_var_intervalo_loop.set(str(acao["intervalo_loop"]))
            self._acao_var_unidade_loop.set(acao["unidade_loop"])
            self._acao_var_repeticoes.set(str(acao["repeticoes"]))
        self._acao_var_a_cada.set(str(acao["a_cada_n"]))
        self._acao_var_intervalo_min.set(str(acao["intervalo_minimo_s"]))
        self._acao_var_espera_clique.set(str(acao["atraso_clique_s"]))
        self._acao_var_espera_mensagem.set(str(acao["atraso_mensagem_s"]))
        self._acao_atualizar_descricao_tipo()
        self._acao_reconstruir_cliques()
        self._acao_atualizar_entrada_msg()
        self._acao_msg.configure(text="")

    def _acao_atualizar_entrada_msg(self):
        ligada = bool(self._acao_var_usar_msg.get())
        self._acao_entrada_msg.configure(state="normal" if ligada else "disabled")
        # Sem mensagem, a espera antes da mensagem não tem o que esperar.
        if ligada:
            self._acao_frame_espera_msg.pack(fill="x", after=self._acao_frame_espera_clique)
        else:
            self._acao_frame_espera_msg.pack_forget()

    def _acao_reconstruir_eventos(self):
        for widget in self._acao_lista.winfo_children():
            widget.destroy()
        for ev in perfis.listar_eventos_perfil(self._perfil_ativo):
            nome = ev["nome"]
            editando = nome == self._evento_ativo
            linha = ctk.CTkFrame(
                self._acao_lista, fg_color=COR_EDICAO if editando else "transparent", corner_radius=8,
            )
            linha.pack(fill="x", pady=2)
            var = ctk.BooleanVar(value=self._acao_de(nome)["ativa"])
            ctk.CTkCheckBox(
                linha, text=nome, variable=var, font=theme.font_corpo(13),
                text_color=theme.TEXT_PRIMARY,
                command=lambda n=nome, v=var: self._acao_marcar_ativo(n, v),
            ).pack(side="left", padx=(8, 0), pady=4)
            ctk.CTkButton(
                linha, text="Editar", width=70,
                command=lambda n=nome: self._acao_editar_evento(n),
                fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=(0, 8), pady=4)
            principal = nome == perfis.NOME_EVENTO_PADRAO
            ctk.CTkButton(
                linha, text="Excluir", width=70,
                command=lambda n=nome: self._acao_excluir_evento(n),
                state="disabled" if principal else "normal",
                fg_color=theme.RED_DANGER, hover_color=theme.RED_DANGER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=4, pady=4)
            ctk.CTkButton(
                linha, text="↓", width=30, command=lambda n=nome: self._acao_mover_evento(n, 1),
                fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=2, pady=4)
            ctk.CTkButton(
                linha, text="↑", width=30, command=lambda n=nome: self._acao_mover_evento(n, -1),
                fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=2, pady=4)

    def _acao_reconstruir_cliques(self):
        for widget in self._acao_lista_cliques.winfo_children():
            widget.destroy()
        acao = self._acao_carregar()
        proprios = acao["cliques"]
        if proprios:
            lista = proprios
            somente_leitura = False
            self._acao_lbl_cliques.configure(text=f"{len(lista)} clique(s) neste evento.", text_color=theme.GREEN_OK)
        else:
            efetiva = self._acao_efetiva(self._evento_ativo)
            lista = efetiva["cliques"]
            somente_leitura = True
            principal = perfis.evento_principal(self._perfil_ativo)
            if not acao["usar_cliques"]:
                lista = []
            if lista and acao["usar_cliques"]:
                self._acao_lbl_cliques.configure(
                    text=f"Sem cliques próprios: usando os do evento \"{principal}\" (herdados).",
                    text_color=theme.BLUE,
                )
            else:
                self._acao_lbl_cliques.configure(text="Nenhum clique marcado.", text_color=theme.TEXT_MUTED)

        for i, (x, y) in enumerate(lista):
            linha = ctk.CTkFrame(self._acao_lista_cliques, fg_color=theme.BG_APP, corner_radius=8)
            linha.pack(fill="x", pady=3)
            ctk.CTkLabel(
                linha, text=f"{i + 1}.  ({x}, {y})", font=theme.font_corpo_bold(12),
                text_color=theme.TEXT_PRIMARY,
            ).pack(side="left", padx=10, pady=6)
            if somente_leitura:
                continue
            ctk.CTkButton(
                linha, text="Remover", width=70, command=lambda k=i: self._acao_remover_clique(k),
                fg_color=theme.RED_DANGER, hover_color=theme.RED_DANGER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=(4, 8), pady=6)
            ctk.CTkButton(
                linha, text="Recapturar", width=90, command=lambda k=i: self._acao_recapturar_clique(k),
                fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=4, pady=6)
            ctk.CTkButton(
                linha, text="↓", width=34, command=lambda k=i: self._acao_mover_clique(k, 1),
                state="normal" if i < len(lista) - 1 else "disabled",
                fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=4, pady=6)
            ctk.CTkButton(
                linha, text="↑", width=34, command=lambda k=i: self._acao_mover_clique(k, -1),
                state="normal" if i > 0 else "disabled",
                fg_color=theme.GRAY_BTN, hover_color=theme.GRAY_BTN_HOVER,
                text_color=theme.TEXT_PRIMARY, corner_radius=8,
            ).pack(side="right", padx=4, pady=6)

        self._acao_btn_add_clique.configure(state="normal" if acao["usar_cliques"] else "disabled")

    def _acao_atualizar_descricao_tipo(self):
        loop = self._acao_var_tipo.get() == "Loop"
        if loop:
            texto = ("Loop: quando a imagem aparece, faz a ação (cliques e mensagem). "
                     "Depois repete a ação no intervalo escolhido, pelo número de vezes "
                     "indicado. Com 0 repetições, repete sem parar.")
            self._acao_frame_periodica.pack(anchor="w", after=self._acao_lbl_tipo)
        else:
            texto = ("Uma vez: quando a imagem aparece, faz a ação uma única vez.")
            self._acao_frame_periodica.pack_forget()
        self._acao_lbl_tipo.configure(text=texto)

    # ------------------------------------------------------------------
    # Eventos
    # ------------------------------------------------------------------
    def _acao_editar_evento(self, nome: str):
        self._selecionar_evento(nome)
        self._acao_preparar()

    def _acao_novo_evento(self):
        nome = simpledialog.askstring("Novo evento", "Nome do evento:", parent=self)
        if not nome or not nome.strip():
            return
        try:
            criado = perfis.criar_evento_perfil(self._perfil_ativo, nome.strip())
        except ValueError as erro:
            self._acao_mostrar_msg(str(erro), theme.RED_DANGER)
            return
        self._acao_editar_evento(criado)
        self._acao_mostrar_msg("Evento criado. Calibre a imagem dele e marque \"ativo\".", theme.GREEN_OK)

    def _acao_mover_evento(self, nome: str, direcao: int):
        perfis.mover_evento_perfil(self._perfil_ativo, nome, direcao)
        self._acao_reconstruir_eventos()
        self._acao_mostrar_msg(
            "Ordem dos eventos atualizada. O primeiro da lista é a referência dos cliques herdados.",
            theme.GREEN_OK,
        )

    def _acao_excluir_evento(self, nome: str):
        if not messagebox.askyesno(
            "Excluir evento",
            f"Excluir o evento \"{nome}\"? A imagem calibrada e a ação dele serão apagadas.",
            parent=self,
        ):
            return
        try:
            perfis.excluir_evento_perfil(self._perfil_ativo, nome)
        except ValueError as erro:
            self._acao_mostrar_msg(str(erro), theme.RED_DANGER)
            return
        if nome == self._evento_ativo:
            restantes = [ev["nome"] for ev in perfis.listar_eventos_perfil(self._perfil_ativo)]
            self._selecionar_evento(restantes[0] if restantes else perfis.NOME_EVENTO_PADRAO)
            self._acao_preparar()
        else:
            self._acao_reconstruir_eventos()
        self._acao_mostrar_msg(f"Evento \"{nome}\" excluído.", theme.GREEN_OK)

    def _acao_renomear(self):
        novo = self._acao_var_nome.get()
        try:
            final = perfis.renomear_evento_perfil(self._perfil_ativo, self._evento_ativo, novo)
        except ValueError as erro:
            self._acao_mostrar_msg(str(erro), theme.RED_DANGER)
            return
        self._acao_editar_evento(final)
        self._acao_mostrar_msg(f"Evento renomeado para \"{final}\".", theme.GREEN_OK)

    def _acao_marcar_ativo(self, nome: str, var):
        acao = self._acao_de(nome)
        if not var.get():
            acao["ativa"] = False
            self._acao_salvar_de(nome, acao)
            self._acao_mostrar_msg(f"\"{nome}\" desativado.", theme.YELLOW_ALERT)
            self._aplicar_modo_acao()
            self._acao_aviso_reinicio()
            return
        if acao["usar_imagem"] and not calibracao.existe_calibracao_salva(self._perfil_ativo, nome):
            var.set(False)
            self._acao_mostrar_msg(f"Calibre a imagem de \"{nome}\" antes de ativá-lo.", theme.RED_DANGER)
            return
        efetiva = self._acao_efetiva(nome)
        if not at.acao_ativa({**efetiva, "ativa": True}):
            var.set(False)
            self._acao_mostrar_msg(
                "Não há nada para fazer: marque cliques ou ligue a mensagem.", theme.RED_DANGER,
            )
            return
        acao["ativa"] = True
        self._acao_salvar_de(nome, acao)
        self._acao_mostrar_msg(f"\"{nome}\" ativo.", theme.GREEN_OK)
        self._aplicar_modo_acao()
        self._acao_aviso_reinicio()

    # ------------------------------------------------------------------
    # Cliques
    # ------------------------------------------------------------------
    def _acao_alternar_cliques(self):
        acao = self._acao_carregar()
        acao["usar_cliques"] = bool(self._acao_var_usar_cliques.get())
        self._acao_salvar(acao)
        self._acao_reconstruir_cliques()
        self._acao_aviso_reinicio()

    def _aplicar_visibilidade_imagem(self):
        """Com disparo pela imagem, mostra a imagem e 'Executar a cada N'.
        Sem imagem, oculta os dois: o evento começa ao iniciar a captura."""
        if self._acao_var_usar_imagem.get():
            self._acao_card_imagem.pack(fill="x", pady=(0, 12), after=self._acao_card_disparo_ref())
            self._acao_frame_a_cada.pack(fill="x", before=self._acao_frame_intervalo_min)
        else:
            self._acao_card_imagem.pack_forget()
            self._acao_frame_a_cada.pack_forget()

    def _acao_card_disparo_ref(self):
        return self._acao_card_disparo

    def _acao_alternar_imagem(self):
        acao = self._acao_carregar()
        acao["usar_imagem"] = bool(self._acao_var_usar_imagem.get())
        self._acao_salvar(acao)
        self._aplicar_visibilidade_imagem()
        if acao["usar_imagem"]:
            self._acao_mostrar_msg("O evento dispara quando a imagem aparecer.", theme.GREEN_OK)
        else:
            self._acao_mostrar_msg(
                "O evento começa sozinho quando você iniciar a captura.", theme.GREEN_OK,
            )
        self._acao_aviso_reinicio()

    def _acao_alternar_mensagem(self):
        acao = self._acao_carregar()
        acao["usar_mensagem"] = bool(self._acao_var_usar_msg.get())
        self._acao_salvar(acao)
        self._acao_atualizar_entrada_msg()
        self._acao_aviso_reinicio()

    def _acao_contagem(self, segundos, mensagem, ao_fim):
        if segundos == 0:
            ao_fim()
            return
        self._acao_mostrar_msg(f"{mensagem} em {segundos}…")
        self.after(1000, lambda: self._acao_contagem(segundos - 1, mensagem, ao_fim))

    def _acao_capturar_ponto(self, ao_capturar, mensagem):
        """Conta e lê a posição do cursor. Usado por adicionar e recapturar."""
        if self._acao_ocupado:
            return
        self._acao_ocupado = True
        self._acao_mostrar_msg(f"{mensagem}. Posicione o mouse e espere.")

        def ler():
            self._acao_ocupado = False
            ao_capturar(list(at.posicao_cursor()))

        self.after(300, lambda: self._acao_contagem(SEGUNDOS_CONTAGEM, "Lendo a posição", ler))

    def _acao_adicionar_clique(self):
        def adicionar(ponto):
            acao = self._acao_carregar()
            acao["cliques"] = list(acao["cliques"]) + [ponto]
            self._acao_salvar_lista(acao, f"Clique {len(acao['cliques'])} adicionado em ({ponto[0]}, {ponto[1]}).")
        self._acao_capturar_ponto(adicionar, "Adicionar clique")

    def _acao_recapturar_clique(self, indice: int):
        def trocar(ponto):
            acao = self._acao_carregar()
            lista = list(acao["cliques"])
            lista[indice] = ponto
            acao["cliques"] = lista
            self._acao_salvar_lista(acao, f"Clique {indice + 1} atualizado para ({ponto[0]}, {ponto[1]}).")
        self._acao_capturar_ponto(trocar, f"Recapturar clique {indice + 1}")

    def _acao_remover_clique(self, indice: int):
        acao = self._acao_carregar()
        lista = list(acao["cliques"])
        del lista[indice]
        acao["cliques"] = lista
        self._acao_salvar_lista(acao, f"Clique {indice + 1} removido.")

    def _acao_mover_clique(self, indice: int, direcao: int):
        acao = self._acao_carregar()
        lista = list(acao["cliques"])
        destino = indice + direcao
        if destino < 0 or destino >= len(lista):
            return
        lista[indice], lista[destino] = lista[destino], lista[indice]
        acao["cliques"] = lista
        self._acao_salvar_lista(acao, "Ordem dos cliques atualizada.")

    def _acao_salvar_lista(self, acao: dict, mensagem: str):
        self._acao_salvar(acao)
        self._acao_reconstruir_cliques()
        self._acao_mostrar_msg(mensagem, theme.GREEN_OK)
        self._acao_aviso_reinicio()

    # ------------------------------------------------------------------
    # Mensagem, modo, variação e espera
    # ------------------------------------------------------------------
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
        loop = self._acao_var_tipo.get() == "Loop"
        acao = self._acao_carregar()
        usa_imagem = bool(acao["usar_imagem"])
        try:
            a_cada = int(self._acao_var_a_cada.get()) if usa_imagem else acao["a_cada_n"]
            intervalo_min = int(self._acao_var_intervalo_min.get())
            if loop:
                repeticoes = int(self._acao_var_repeticoes.get())
                intervalo_loop = int(self._acao_var_intervalo_loop.get())
        except ValueError:
            self._acao_mostrar_msg("Use apenas números inteiros nos campos de tempo e variação.", theme.RED_DANGER)
            return
        if a_cada < 1:
            self._acao_mostrar_msg("\"Executar a cada N aparições\" deve ser 1 ou mais.", theme.RED_DANGER)
            return
        if intervalo_min < 0:
            self._acao_mostrar_msg("O intervalo mínimo não pode ser negativo.", theme.RED_DANGER)
            return
        if loop:
            if repeticoes < 0:
                self._acao_mostrar_msg("O número de repetições não pode ser negativo (use 0 para sem parar).", theme.RED_DANGER)
                return
            if intervalo_loop < 1:
                self._acao_mostrar_msg("O intervalo deve ser de pelo menos 1.", theme.RED_DANGER)
                return
            acao["repeticoes"] = repeticoes
            acao["intervalo_loop"] = intervalo_loop
            acao["unidade_loop"] = self._acao_var_unidade_loop.get()
        acao["tipo"] = "loop" if loop else "unica"
        acao["a_cada_n"] = a_cada
        acao["intervalo_minimo_s"] = intervalo_min
        self._acao_salvar(acao)
        if loop:
            unidade = acao["unidade_loop"]
            vezes = "sem parar" if repeticoes == 0 else f"{repeticoes} vez(es) além da primeira"
            self._acao_mostrar_msg(f"Loop salvo: a cada {intervalo_loop} {unidade}, {vezes}.", theme.GREEN_OK)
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
        self._acao_mostrar_msg(f"Espera salva: clique em {clique} s, mensagem {mensagem} s depois.", theme.GREEN_OK)
        self._acao_aviso_reinicio()

    # ------------------------------------------------------------------
    # Teste
    # ------------------------------------------------------------------
    def _acao_testar(self):
        if self._acao_ocupado:
            return
        efetiva = self._acao_efetiva(self._evento_ativo)
        cliques = efetiva["cliques"] if efetiva["usar_cliques"] else []
        texto = efetiva["texto"] if efetiva["usar_mensagem"] else None
        if not cliques and texto is None:
            self._acao_mostrar_msg("Nada para testar: marque cliques ou ligue a mensagem.", theme.RED_DANGER)
            return
        self._acao_ocupado = True
        self.after(300, lambda: self._acao_contagem(
            SEGUNDOS_CONTAGEM, "Clique na janela de destino agora. Enviando em",
            self._acao_executar_teste,
        ))

    def _acao_executar_teste(self):
        efetiva = self._acao_efetiva(self._evento_ativo)
        passos = []
        if efetiva["usar_cliques"]:
            passos += at.passos_cliques(efetiva["cliques"])
        if efetiva["usar_mensagem"]:
            passos += at.passos_mensagem(efetiva["texto"])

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
            self.btn_testar_alarme.configure(text="🔔  Testar mensagem", command=self._acao_testar)
        else:
            try:
                self.frame_conexao.pack(pady=10, padx=20, fill="x", after=self.frame_controle)
            except Exception:
                self.frame_conexao.pack(pady=10, padx=20, fill="x")
            self.btn_testar_alarme.configure(text="🔔  Testar alarme", command=self._testar_alarme)
