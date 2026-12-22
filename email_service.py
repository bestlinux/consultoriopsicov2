"""
Serviço de E-mail e Geração de Convites de Calendário (.ics / iCalendar)
Baseado na lógica original de SendInviteCalendar.cs do ApiConsultorio.
"""

import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Optional, Tuple

import config

ORGANIZADOR_NOME = "Aparecida Gago Machado"
ORGANIZADOR_CRP = "CRP 06/149382"
ORGANIZADOR_EMAIL = "aparecidagago@gmail.com"
ASSUNTO_PADRAO = "Sessao de Psicoterapia"


def obter_whereby_url() -> Optional[str]:
    """Retorna o link configurado da sala online (Whereby), ou None se não configurado."""
    return config.get_whereby_room_url()


def _formatar_dt_ics(dt: datetime) -> str:
    """Formata um datetime local para o formato iCalendar YYYYMMDDTHHMMSS."""
    return dt.strftime("%Y%m%dT%H%M%S")


def gerar_conteudo_ics(
    paciente_nome: str,
    paciente_email: str,
    inicio_sessao: datetime,
    fim_sessao: datetime,
    tipo_recorrencia: int = 0,
    numero_recorrencias: int = 1,
    local_sessao: Optional[str] = None,
) -> str:
    """
    Gera o conteúdo de um arquivo .ics (iCalendar VEVENT) compatível com Google Calendar,
    Outlook e Apple Calendar, incluindo regra RRULE para recorrência Semanal (5) ou Quinzenal (6).
    """
    uid = str(uuid.uuid4())
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dtstart = _formatar_dt_ics(inicio_sessao)
    dtend = _formatar_dt_ics(fim_sessao)
    location = local_sessao or obter_whereby_url() or "Atendimento Online"

    descricao = (
        f"Sessao de Psicoterapia com {ORGANIZADOR_NOME} ({ORGANIZADOR_CRP}).\\n"
        f"Paciente: {paciente_nome}\\n"
        f"Link/Local: {location}"
    )

    rrule_line = ""
    qtd = max(1, int(numero_recorrencias or 1))
    if tipo_recorrencia == 5 and qtd > 1:
        rrule_line = f"RRULE:FREQ=WEEKLY;INTERVAL=1;COUNT={qtd}\r\n"
    elif tipo_recorrencia == 6 and qtd > 1:
        rrule_line = f"RRULE:FREQ=WEEKLY;INTERVAL=2;COUNT={qtd}\r\n"

    attendee_line = ""
    if paciente_email and "@" in paciente_email:
        attendee_line = (
            f"ATTENDEE;CUTYPE=INDIVIDUAL;ROLE=REQ-PARTICIPANT;"
            f"PARTSTAT=NEEDS-ACTION;RSVP=TRUE;CN={paciente_nome}:mailto:{paciente_email.strip()}\r\n"
        )

    ics = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//Consultorio Psico//Aparecida Gago Machado//PT\r\n"
        "CALSCALE:GREGORIAN\r\n"
        "METHOD:REQUEST\r\n"
        "BEGIN:VEVENT\r\n"
        f"UID:{uid}\r\n"
        f"DTSTAMP:{dtstamp}\r\n"
        f"DTSTART:{dtstart}\r\n"
        f"DTEND:{dtend}\r\n"
        f"{rrule_line}"
        f"SUMMARY:{ASSUNTO_PADRAO} - {paciente_nome}\r\n"
        f"DESCRIPTION:{descricao}\r\n"
        f"LOCATION:{location}\r\n"
        f"ORGANIZER;CN={ORGANIZADOR_NOME}:mailto:{ORGANIZADOR_EMAIL}\r\n"
        f"{attendee_line}"
        "STATUS:CONFIRMED\r\n"
        "SEQUENCE:0\r\n"
        "BEGIN:VALARM\r\n"
        "TRIGGER:-PT15M\r\n"
        "ACTION:DISPLAY\r\n"
        "DESCRIPTION:Lembrete de Sessao de Psicoterapia\r\n"
        "END:VALARM\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    return ics


def enviar_email_agendamento(
    paciente_nome: str,
    paciente_email: str,
    inicio_sessao: datetime,
    fim_sessao: datetime,
    tipo_recorrencia: int = 0,
    numero_recorrencias: int = 1,
    tipo_consulta: int = 1,
) -> Tuple[bool, str, str]:
    """
    Gera o arquivo .ics do agendamento e tenta enviar por SMTP caso SMTP_PASSWORD esteja configurado.
    Retorna: (enviado_smtp: bool, mensagem: str, conteudo_ics: str)
    """
    whereby_url = obter_whereby_url()
    if tipo_consulta == 1:
        local_sessao = whereby_url or "Atendimento Online"
    else:
        local_sessao = "Consultório Presencial"

    ics_content = gerar_conteudo_ics(
        paciente_nome=paciente_nome,
        paciente_email=paciente_email or "",
        inicio_sessao=inicio_sessao,
        fim_sessao=fim_sessao,
        tipo_recorrencia=tipo_recorrencia,
        numero_recorrencias=numero_recorrencias,
        local_sessao=local_sessao,
    )

    if not paciente_email or "@" not in paciente_email:
        return False, "Paciente não possui e-mail válido cadastrado. O convite .ics foi gerado para download.", ics_content

    smtp_cfg = config.get_smtp_config()
    smtp_host = smtp_cfg["host"]
    smtp_port = smtp_cfg["port"]
    smtp_user = smtp_cfg["user"]
    smtp_password = smtp_cfg["password"]

    if not smtp_password:
        return (
            False,
            "Convite .ics gerado com sucesso! (Configure SMTP_PASSWORD no .env para envio automático por e-mail).",
            ics_content,
        )

    try:
        msg = EmailMessage()
        msg["Subject"] = f"{ASSUNTO_PADRAO} - {inicio_sessao.strftime('%d/%m/%Y %H:%M')}"
        msg["From"] = f"{ORGANIZADOR_NOME} <{smtp_user}>"
        msg["To"] = paciente_email.strip()

        recorrencia_txt = "Única"
        if tipo_recorrencia == 5:
            recorrencia_txt = f"Semanal ({numero_recorrencias} sessões)"
        elif tipo_recorrencia == 6:
            recorrencia_txt = f"Quinzenal ({numero_recorrencias} sessões)"

        corpo = (
            f"Olá, {paciente_nome}!\n\n"
            f"Sua sessão de psicoterapia foi agendada:\n"
            f"- Data/Hora de Início: {inicio_sessao.strftime('%d/%m/%Y às %H:%M')}\n"
            f"- Término: {fim_sessao.strftime('%d/%m/%Y às %H:%M')}\n"
            f"- Modalidade: {'Online' if tipo_consulta == 1 else 'Presencial'}\n"
            f"- Local / Link: {local_sessao}\n"
            f"- Recorrência: {recorrencia_txt}\n\n"
            f"Segue em anexo o convite para adicionar à sua agenda (invite.ics).\n\n"
            f"Atenciosamente,\n"
            f"{ORGANIZADOR_NOME} - {ORGANIZADOR_CRP}\n"
            f"{ORGANIZADOR_EMAIL}"
        )
        msg.set_content(corpo)
        msg.add_attachment(
            ics_content.encode("utf-8"),
            maintype="text",
            subtype="calendar",
            filename="invite.ics",
        )

        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)

        return True, f"E-mail de agendamento enviado com sucesso para {paciente_email}!", ics_content
    except Exception as ex:
        return False, f"Convite .ics gerado, mas falha no envio SMTP: {ex}", ics_content
