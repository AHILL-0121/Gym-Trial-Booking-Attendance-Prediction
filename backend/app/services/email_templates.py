"""
Premium dark-luxury HTML email templates for MONOLITH Gym Booking.
Color direction: black / charcoal surfaces with electric blue (#2563EB / #38BDF8) accents.
"""

from html import escape
from typing import Optional


def _wrap_layout(*, badge: str, badge_color: str, heading: str, body_html: str, cta_label: str, cta_url: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape(heading)}</title>
</head>
<body style="margin:0;padding:0;background-color:#050608;font-family:'Segoe UI',Inter,Arial,sans-serif;color:#e2e8f0;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#050608;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:580px;background-color:#0b0e14;border:1px solid #1e2430;border-radius:18px;overflow:hidden;">
          <!-- Header -->
          <tr>
            <td style="padding:28px 32px;border-bottom:1px solid #1a202c;background:linear-gradient(135deg,#090c12 0%,#0f172a 100%);">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td>
                    <span style="display:inline-block;font-size:18px;font-weight:700;letter-spacing:0.26em;color:#ffffff;text-transform:uppercase;">MONOLITH</span>
                    <span style="display:block;font-size:10px;letter-spacing:0.22em;color:#38bdf8;text-transform:uppercase;margin-top:4px;">ATHLETIC CLUB</span>
                  </td>
                  <td align="right">
                    <span style="display:inline-block;padding:5px 12px;border-radius:999px;font-size:10px;font-weight:700;letter-spacing:0.14em;text-transform:uppercase;color:{badge_color};border:1px solid {badge_color}55;background-color:{badge_color}18;">{escape(badge)}</span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <!-- Content -->
          <tr>
            <td style="padding:32px;">
              <h1 style="margin:0 0 16px 0;font-size:24px;font-weight:600;line-height:1.25;color:#ffffff;">{escape(heading)}</h1>
              {body_html}
              <table role="presentation" cellspacing="0" cellpadding="0" style="margin-top:28px;">
                <tr>
                  <td style="border-radius:999px;background-color:#2563eb;">
                    <a href="{escape(cta_url)}" style="display:inline-block;padding:13px 28px;font-size:12px;font-weight:600;letter-spacing:0.12em;text-transform:uppercase;color:#ffffff;text-decoration:none;">{escape(cta_label)}</a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <!-- Footer -->
          <tr>
            <td style="padding:20px 32px;border-top:1px solid #1a202c;background-color:#07090d;">
              <p style="margin:0;font-size:11px;line-height:1.6;color:#64748b;">
                This is an automated message from MONOLITH Athletic Club &amp; Gym Booking.
                Please do not reply with sensitive personal details or passwords.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _details_table(rows: list[tuple[str, str]]) -> str:
    row_html = "".join(
        f"""<tr>
              <td style="padding:10px 14px;border-bottom:1px solid #1e2430;font-size:11px;text-transform:uppercase;letter-spacing:0.12em;color:#94a3b8;width:36%;">{escape(label)}</td>
              <td style="padding:10px 14px;border-bottom:1px solid #1e2430;font-size:13px;font-weight:600;color:#f8fafc;">{escape(value)}</td>
            </tr>"""
        for label, value in rows
    )
    return f"""<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:20px 0;background-color:#0f141d;border:1px solid #1e2430;border-radius:12px;overflow:hidden;">
      {row_html}
    </table>"""


def render_welcome_email(*, full_name: str, frontend_url: str) -> tuple[str, str, str]:
    subject = "Welcome to MONOLITH Athletic Club"
    body_html = f"""
      <p style="margin:0 0 14px 0;font-size:14px;line-height:1.65;color:#cbd5e1;">
        Hi <strong style="color:#ffffff;">{escape(full_name)}</strong>,
      </p>
      <p style="margin:0 0 14px 0;font-size:14px;line-height:1.65;color:#cbd5e1;">
        Your visitor account is now active. You can browse live class schedules, submit trial booking requests, receive instant updates, and track your booking status with your unique booking code.
      </p>
    """
    html = _wrap_layout(
        badge="WELCOME",
        badge_color="#38bdf8",
        heading="Your Account Is Ready",
        body_html=body_html,
        cta_label="Browse Classes",
        cta_url=f"{frontend_url.rstrip('/')}/dashboard",
    )
    text = (
        f"Welcome to MONOLITH Athletic Club, {full_name}!\n\n"
        f"Your account is now active. Browse live schedules and request a trial session at:\n"
        f"{frontend_url.rstrip('/')}/dashboard\n"
    )
    return subject, html, text


def render_booking_submitted_email(
    *,
    full_name: str,
    booking_code: str,
    class_name: str,
    schedule_date: str,
    time_range: str,
    room: str,
    frontend_url: str,
) -> tuple[str, str, str]:
    subject = f"Booking Request Received — {booking_code}"
    body_html = f"""
      <p style="margin:0 0 14px 0;font-size:14px;line-height:1.65;color:#cbd5e1;">
        Hi <strong style="color:#ffffff;">{escape(full_name)}</strong>, your trial booking request has been submitted and is currently <strong style="color:#fbbf24;">PENDING manager approval</strong>.
      </p>
      <div style="margin:20px 0;padding:18px;border-radius:12px;border:1px solid #2563eb66;background-color:#2563eb14;text-align:center;">
        <span style="display:block;font-size:10px;letter-spacing:0.2em;text-transform:uppercase;color:#38bdf8;">Unique Booking Code</span>
        <span style="display:block;margin-top:6px;font-family:monospace;font-size:26px;font-weight:700;letter-spacing:0.16em;color:#ffffff;">{escape(booking_code)}</span>
      </div>
      {_details_table([
          ("Class", class_name),
          ("Date", schedule_date),
          ("Time", time_range),
          ("Room", room),
          ("Status", "PENDING (Awaiting Approval)"),
      ])}
      <p style="margin:0;font-size:13px;line-height:1.6;color:#94a3b8;">
        We will notify you by email and in your dashboard as soon as the manager reviews your request.
      </p>
    """
    status_url = f"{frontend_url.rstrip('/')}/status?code={booking_code}"
    html = _wrap_layout(
        badge="PENDING",
        badge_color="#fbbf24",
        heading="Trial Booking Request Submitted",
        body_html=body_html,
        cta_label="Track Booking Status",
        cta_url=status_url,
    )
    text = (
        f"Hi {full_name},\n\n"
        f"Your trial booking request has been submitted and is PENDING manager approval.\n"
        f"Booking Code: {booking_code}\nClass: {class_name}\nDate: {schedule_date}\n"
        f"Time: {time_range}\nRoom: {room}\n\nTrack status: {status_url}\n"
    )
    return subject, html, text


def render_booking_approved_email(
    *,
    full_name: str,
    booking_code: str,
    class_name: str,
    trainer_name: str,
    schedule_date: str,
    time_range: str,
    room: str,
    note: Optional[str],
    frontend_url: str,
) -> tuple[str, str, str]:
    subject = f"Booking Approved — {booking_code}"
    note_block = (
        f'<p style="margin:14px 0 0 0;padding:12px 14px;border-radius:10px;background-color:#0f172a;border:1px solid #1e293b;font-size:13px;color:#cbd5e1;"><strong style="color:#38bdf8;">Note from manager:</strong> {escape(note)}</p>'
        if note
        else ""
    )
    body_html = f"""
      <p style="margin:0 0 14px 0;font-size:14px;line-height:1.65;color:#cbd5e1;">
        Congratulations, <strong style="color:#ffffff;">{escape(full_name)}</strong>! Your trial booking has been <strong style="color:#34d399;">APPROVED</strong>. We look forward to seeing you on the floor.
      </p>
      {_details_table([
          ("Booking Code", booking_code),
          ("Class", class_name),
          ("Trainer", trainer_name),
          ("Date", schedule_date),
          ("Time", time_range),
          ("Room", room),
          ("Status", "APPROVED"),
      ])}
      {note_block}
    """
    status_url = f"{frontend_url.rstrip('/')}/status?code={booking_code}"
    html = _wrap_layout(
        badge="APPROVED",
        badge_color="#34d399",
        heading="Your Trial Booking Is Approved",
        body_html=body_html,
        cta_label="View Booking",
        cta_url=status_url,
    )
    text = (
        f"Congratulations {full_name}! Your trial booking has been APPROVED.\n"
        f"Booking Code: {booking_code}\nClass: {class_name}\nTrainer: {trainer_name}\n"
        f"Date: {schedule_date}\nTime: {time_range}\nRoom: {room}\n"
        + (f"Note: {note}\n" if note else "")
        + f"\nTrack status: {status_url}\n"
    )
    return subject, html, text


def render_booking_rejected_email(
    *,
    full_name: str,
    booking_code: str,
    class_name: str,
    schedule_date: str,
    time_range: str,
    note: Optional[str],
    frontend_url: str,
) -> tuple[str, str, str]:
    subject = f"Booking Update — {booking_code}"
    note_block = (
        f'<p style="margin:14px 0 0 0;padding:12px 14px;border-radius:10px;background-color:#1f1218;border:1px solid #4c1d2c;font-size:13px;color:#fecdd3;"><strong>Reason / Note:</strong> {escape(note)}</p>'
        if note
        else ""
    )
    body_html = f"""
      <p style="margin:0 0 14px 0;font-size:14px;line-height:1.65;color:#cbd5e1;">
        Hi <strong style="color:#ffffff;">{escape(full_name)}</strong>, unfortunately your trial booking request could not be approved at this time.
      </p>
      {_details_table([
          ("Booking Code", booking_code),
          ("Class", class_name),
          ("Date", schedule_date),
          ("Time", time_range),
          ("Status", "REJECTED"),
      ])}
      {note_block}
      <p style="margin:16px 0 0 0;font-size:13px;line-height:1.6;color:#94a3b8;">
        You are welcome to explore other upcoming sessions in your dashboard.
      </p>
    """
    html = _wrap_layout(
        badge="REJECTED",
        badge_color="#fb7185",
        heading="Trial Booking Not Approved",
        body_html=body_html,
        cta_label="Browse Other Sessions",
        cta_url=f"{frontend_url.rstrip('/')}/dashboard",
    )
    text = (
        f"Hi {full_name},\n\nSorry, your trial booking {booking_code} for {class_name} "
        f"on {schedule_date} ({time_range}) was REJECTED.\n"
        + (f"Reason: {note}\n" if note else "")
        + f"\nBrowse other upcoming sessions: {frontend_url.rstrip('/')}/dashboard\n"
    )
    return subject, html, text


def render_booking_cancelled_email(
    *,
    full_name: str,
    booking_code: str,
    class_name: str,
    schedule_date: str,
    time_range: str,
    reason: Optional[str],
    frontend_url: str,
) -> tuple[str, str, str]:
    subject = f"Booking Cancelled — {booking_code}"
    reason_block = (
        f'<p style="margin:14px 0 0 0;padding:12px 14px;border-radius:10px;background-color:#0f172a;border:1px solid #1e293b;font-size:13px;color:#cbd5e1;"><strong>Cancellation reason:</strong> {escape(reason)}</p>'
        if reason
        else ""
    )
    body_html = f"""
      <p style="margin:0 0 14px 0;font-size:14px;line-height:1.65;color:#cbd5e1;">
        Hi <strong style="color:#ffffff;">{escape(full_name)}</strong>, your trial booking has been cancelled and your reserved spot has been released.
      </p>
      {_details_table([
          ("Booking Code", booking_code),
          ("Class", class_name),
          ("Date", schedule_date),
          ("Time", time_range),
          ("Status", "CANCELLED"),
      ])}
      {reason_block}
    """
    html = _wrap_layout(
        badge="CANCELLED",
        badge_color="#94a3b8",
        heading="Booking Cancellation Confirmed",
        body_html=body_html,
        cta_label="Book Another Class",
        cta_url=f"{frontend_url.rstrip('/')}/dashboard",
    )
    text = (
        f"Hi {full_name},\n\nYour booking {booking_code} for {class_name} "
        f"on {schedule_date} ({time_range}) has been CANCELLED.\n"
        + (f"Reason: {reason}\n" if reason else "")
        + f"\nBook another class: {frontend_url.rstrip('/')}/dashboard\n"
    )
    return subject, html, text
