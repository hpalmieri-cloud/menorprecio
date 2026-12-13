/**
 * menorprecio-email-sender
 * Worker de Cloudflare para enviar correos desde @menorprecio.com.ar usando Resend API:
 * - POST /send: envíos autenticados de difusión (usa SEND_API_KEY o llamada interna).
 * - POST /contacto: formulario público de https://menorprecio.com.ar/contacto.
 * - POST /baja: formulario público de desuscripción https://menorprecio.com.ar/baja.
 */
const FROM = "Menor Precio <hola@menorprecio.com.ar>";
const DESTINO_CONTACTO = "hpbusqueda@gmail.com";
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const RATE_LIMIT_MAX = 5;
const RATE_LIMIT_WINDOW_MS = 10 * 60 * 1000;
const rateLimitMap = new Map();

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("origin") || "";

    if (request.method === "OPTIONS") {
      return handleOptions(url.pathname, origin);
    }

    if (request.method === "GET" && url.pathname === "/") {
      return new Response(landingPage(), {
        headers: { "content-type": "text/html; charset=utf-8" },
      });
    }

    if (url.pathname === "/send" && request.method === "POST") {
      return handleSend(request, env);
    }

    if (url.pathname === "/contacto" && request.method === "POST") {
      return handleContacto(request, env, origin);
    }

    if (url.pathname === "/baja" && request.method === "POST") {
      return handleBaja(request, env, origin);
    }

    return json({ error: "Not found" }, 404);
  },
};

function isAllowedPublicOrigin(origin) {
  if (!origin) return false;
  try {
    const parsed = new URL(origin);
    if (parsed.protocol !== "https:") return false;
    const host = parsed.hostname.toLowerCase();
    return (
      host === "menorprecio.com.ar" ||
      host === "www.menorprecio.com.ar" ||
      host === "menorprecio.pages.dev" ||
      host.endsWith(".menorprecio.pages.dev")
    );
  } catch {
    return false;
  }
}

function handleOptions(pathname, origin) {
  const isPublicForm = pathname === "/contacto" || pathname === "/baja";
  if (isPublicForm && !isAllowedPublicOrigin(origin)) {
    return new Response(null, { status: 403 });
  }
  const allowOrigin = isPublicForm ? origin : "*";
  return new Response(null, {
    status: 204,
    headers: {
      "access-control-allow-origin": allowOrigin,
      "access-control-allow-methods": "GET, POST, OPTIONS",
      "access-control-allow-headers": "Content-Type, Authorization",
      ...(isPublicForm ? { Vary: "Origin" } : {}),
    },
  });
}

function checkRateLimit(ip) {
  const now = Date.now();
  const cutoff = now - RATE_LIMIT_WINDOW_MS;
  const recent = (rateLimitMap.get(ip) || []).filter((ts) => ts > cutoff);
  if (recent.length >= RATE_LIMIT_MAX) {
    rateLimitMap.set(ip, recent);
    return false;
  }
  recent.push(now);
  rateLimitMap.set(ip, recent);
  if (rateLimitMap.size > 1000) {
    for (const [key, timestamps] of rateLimitMap.entries()) {
      if (!timestamps.some((ts) => ts > cutoff)) {
        rateLimitMap.delete(key);
      }
    }
  }
  return true;
}

function isBotcheckTriggered(botcheck) {
  if (typeof botcheck === "boolean") return botcheck;
  if (typeof botcheck === "string") return botcheck.trim().length > 0;
  return Boolean(botcheck);
}

function cleanSubject(str) {
  return String(str || "").replace(/[\r\n]+/g, " ").trim();
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatArgentinaDate(date = new Date()) {
  try {
    return new Intl.DateTimeFormat("es-AR", {
      timeZone: "America/Argentina/Buenos_Aires",
      dateStyle: "short",
      timeStyle: "medium",
    }).format(date);
  } catch {
    return date.toISOString();
  }
}

async function sendViaResend(env, mailPayload) {
  if (!env.RESEND_API_KEY) {
    return {
      ok: false,
      status: 500,
      error: "Falta configurar RESEND_API_KEY en el servidor.",
    };
  }

  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.RESEND_API_KEY}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(mailPayload),
  });

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok || !data || !data.id) {
    const status = res.ok ? 502 : res.status >= 400 ? res.status : 502;
    return {
      ok: false,
      status,
      error: (data && data.message) || "No se pudo enviar el correo en este momento.",
      details: data,
    };
  }

  return { ok: true, id: data.id };
}

async function parseJsonBody(request) {
  try {
    const payload = await request.json();
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
      return { ok: false };
    }
    return { ok: true, payload };
  } catch {
    return { ok: false };
  }
}

async function handlePublicForm(request, env, origin, onValidPayload) {
  if (!isAllowedPublicOrigin(origin)) {
    return json({ ok: false, error: "Origen no autorizado." }, 403, origin || "*");
  }

  const parsed = await parseJsonBody(request);
  if (!parsed.ok) {
    return json({ ok: false, error: "El cuerpo de la solicitud debe ser JSON válido." }, 400, origin);
  }

  const { payload } = parsed;
  if (isBotcheckTriggered(payload.botcheck)) {
    return json({ ok: true, filtered: true }, 200, origin);
  }

  return onValidPayload(payload);
}

async function handleContacto(request, env, origin) {
  return handlePublicForm(request, env, origin, async (payload) => {
    const name = typeof payload.name === "string" ? payload.name.trim() : "";
    const email = typeof payload.email === "string" ? payload.email.trim() : "";
    const rawMotivo = typeof payload.motivo === "string" ? payload.motivo.trim() : "";
    const motivo = rawMotivo || "Consulta general";
    const message = typeof payload.message === "string" ? payload.message.trim() : "";

    if (name.length < 1 || name.length > 120) {
      return json({ ok: false, error: "Ingresá tu nombre (entre 1 y 120 caracteres)." }, 400, origin);
    }
    if (email.length > 200 || !EMAIL_REGEX.test(email)) {
      return json({ ok: false, error: "Ingresá un correo electrónico válido." }, 400, origin);
    }
    if (motivo.length > 150) {
      return json({ ok: false, error: "El motivo es demasiado largo (máximo 150 caracteres)." }, 400, origin);
    }
    if (message.length < 1 || message.length > 5000) {
      return json({ ok: false, error: "Escribí tu mensaje (entre 1 y 5000 caracteres)." }, 400, origin);
    }

    const ip = request.headers.get("cf-connecting-ip") || "unknown";
    if (!checkRateLimit(ip)) {
      return json(
        {
          ok: false,
          error: "Enviaste demasiados mensajes en poco tiempo. Esperá unos minutos o escribinos a hola@menorprecio.com.ar.",
        },
        429,
        origin
      );
    }

    const fechaAr = formatArgentinaDate();
    const subject = cleanSubject(`[Contacto Menor Precio] ${motivo} — ${name}`);
    const text = [
      "Nuevo mensaje desde el formulario de contacto de menorprecio.com.ar",
      "",
      `Fecha (AR): ${fechaAr}`,
      `Nombre: ${name}`,
      `Correo: ${email}`,
      `Motivo: ${motivo}`,
      "",
      "Mensaje:",
      message,
    ].join("\n");

    const html = `
      <div style="font-family: system-ui, -apple-system, sans-serif; color: #1f2937; max-width: 640px; line-height: 1.55;">
        <h2 style="color: #12496b; margin: 0 0 12px;">Nuevo mensaje de contacto — Menor Precio</h2>
        <table style="border-collapse: collapse; width: 100%; margin-bottom: 16px; font-size: 14px;">
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600; width: 130px;">Fecha (AR)</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;">${escapeHtml(fechaAr)}</td></tr>
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600;">Nombre</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;">${escapeHtml(name)}</td></tr>
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600;">Correo</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;"><a href="mailto:${escapeHtml(email)}">${escapeHtml(email)}</a></td></tr>
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600;">Motivo</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;">${escapeHtml(motivo)}</td></tr>
        </table>
        <div style="background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 14px; white-space: pre-wrap;">${escapeHtml(message)}</div>
      </div>
    `;

    try {
      const result = await sendViaResend(env, {
        from: FROM,
        to: [DESTINO_CONTACTO],
        reply_to: email,
        subject,
        text,
        html,
      });

      if (!result.ok) {
        return json({ ok: false, error: result.error, details: result.details }, result.status, origin);
      }
      return json({ ok: true, id: result.id, provider: "resend" }, 200, origin);
    } catch (err) {
      return json({ ok: false, error: err.message || "Error inesperado al enviar." }, 502, origin);
    }
  });
}

async function handleBaja(request, env, origin) {
  return handlePublicForm(request, env, origin, async (payload) => {
    const email = typeof payload.email === "string" ? payload.email.trim() : "";
    const rawMotivo = typeof payload.motivo === "string" ? payload.motivo.trim() : "";
    const motivo = rawMotivo || "No especificado";
    const fechaSolicitud =
      typeof payload.fecha_solicitud === "string" && payload.fecha_solicitud.trim()
        ? payload.fecha_solicitud.trim().slice(0, 64)
        : new Date().toISOString();

    if (email.length > 200 || !EMAIL_REGEX.test(email)) {
      return json({ ok: false, error: "Ingresá un correo electrónico válido." }, 400, origin);
    }
    if (motivo.length > 200) {
      return json({ ok: false, error: "El motivo es demasiado largo (máximo 200 caracteres)." }, 400, origin);
    }

    const ip = request.headers.get("cf-connecting-ip") || "unknown";
    if (!checkRateLimit(ip)) {
      return json(
        {
          ok: false,
          error: "Enviaste demasiadas solicitudes en poco tiempo. Escribinos a hola@menorprecio.com.ar y te damos de baja en el acto.",
        },
        429,
        origin
      );
    }

    const fechaAr = formatArgentinaDate();
    const subject = cleanSubject(`[BAJA DE CORREOS] ${email} — Menor Precio`);
    const text = [
      "Solicitud de baja de lista de difusión — menorprecio.com.ar",
      "",
      `Fecha (AR): ${fechaAr}`,
      `Fecha cliente: ${fechaSolicitud}`,
      `Correo a dar de baja: ${email}`,
      `Motivo: ${motivo}`,
    ].join("\n");

    const html = `
      <div style="font-family: system-ui, -apple-system, sans-serif; color: #1f2937; max-width: 640px; line-height: 1.55;">
        <h2 style="color: #b91c1c; margin: 0 0 12px;">Solicitud de baja de correos — Menor Precio</h2>
        <table style="border-collapse: collapse; width: 100%; font-size: 14px;">
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600; width: 160px;">Correo a dar de baja</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;"><strong>${escapeHtml(email)}</strong></td></tr>
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600;">Motivo</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;">${escapeHtml(motivo)}</td></tr>
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600;">Fecha (AR)</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;">${escapeHtml(fechaAr)}</td></tr>
          <tr><td style="padding: 6px 10px; border: 1px solid #e5e7eb; font-weight: 600;">Timestamp solicitud</td><td style="padding: 6px 10px; border: 1px solid #e5e7eb;">${escapeHtml(fechaSolicitud)}</td></tr>
        </table>
      </div>
    `;

    try {
      const result = await sendViaResend(env, {
        from: FROM,
        to: [DESTINO_CONTACTO],
        reply_to: email,
        subject,
        text,
        html,
      });

      if (!result.ok) {
        return json({ ok: false, error: result.error, details: result.details }, result.status, origin);
      }
      return json({ ok: true, id: result.id, provider: "resend" }, 200, origin);
    } catch (err) {
      return json({ ok: false, error: err.message || "Error inesperado al registrar la baja." }, 502, origin);
    }
  });
}

async function handleSend(request, env) {
  const origin = request.headers.get("origin") || "";
  const secFetch = request.headers.get("sec-fetch-site") || "";
  const isInternal =
    secFetch === "same-origin" ||
    origin.includes("workers.dev") ||
    origin.includes("menorprecio.com.ar");

  if (!isInternal && env.SEND_API_KEY) {
    const auth = request.headers.get("authorization") || "";
    if (auth !== `Bearer ${env.SEND_API_KEY}`) {
      return json({ error: "Unauthorized" }, 401);
    }
  }

  let payload;
  try {
    payload = await request.json();
  } catch {
    return json({ error: "El body debe ser JSON valido" }, 400);
  }

  const { to, subject, text, html, replyTo } = payload || {};

  if (!to || !subject || (!text && !html)) {
    return json({ error: "Campos requeridos: to, subject y (text o html)" }, 400);
  }

  const toArray = Array.isArray(to) ? to : [to];

  try {
    const result = await sendViaResend(env, {
      from: FROM,
      to: toArray,
      subject,
      ...(text ? { text } : {}),
      ...(html
        ? { html }
        : {
            html: `<div style="font-family: sans-serif; line-height: 1.6;">${String(text).replace(
              /\n/g,
              "<br>"
            )}</div>`,
          }),
      reply_to: replyTo || "hola@menorprecio.com.ar",
    });

    if (!result.ok) {
      return json({ ok: false, error: result.error, details: result.details }, result.status);
    }

    return json({ ok: true, id: result.id, provider: "resend" });
  } catch (err) {
    return json({ ok: false, error: err.message }, 502);
  }
}

function json(data, status = 200, allowOrigin = "*") {
  return new Response(JSON.stringify(data, null, 2), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "access-control-allow-origin": allowOrigin,
      "access-control-allow-headers": "Content-Type, Authorization",
      ...(allowOrigin !== "*" ? { Vary: "Origin" } : {}),
    },
  });
}

function landingPage() {
  return `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Menor Precio - Envio de Correos</title>
  <style>
    :root { color-scheme: light dark; }
    body { font: 15px/1.6 system-ui, -apple-system, sans-serif; max-width: 640px; margin: 3rem auto; padding: 0 1.25rem; }
    h1 { font-size: 1.4rem; margin-bottom: .25rem; color: #12496b; }
    p.sub { color: #666; margin-top: 0; }
    .badge { display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 12px; background: #e6f4ea; color: #137333; font-weight: 600; }
    label { display: block; margin-top: 1rem; font-weight: 600; font-size: .85rem; }
    input, textarea { width: 100%; padding: .65rem .75rem; margin-top: .3rem; box-sizing: border-box;
      border: 1px solid #ccc; border-radius: 6px; font: inherit; background: transparent; color: inherit; }
    button { margin-top: 1.25rem; padding: .7rem 1.4rem; border: 0; border-radius: 6px;
      background: #12496b; color: #fff; font-weight: 600; cursor: pointer; font-size: 1rem; }
    button:disabled { opacity: .6; }
    pre { background: rgba(127,127,127,.12); padding: .9rem; border-radius: 6px; overflow-x: auto; font-size: .85rem; margin-top: 1.2rem; }
  </style>
</head>
<body>
  <h1>Menor Precio - Email Sender</h1>
  <p class="sub">Envia correos oficiales desde <code>${FROM}</code> con <span class="badge">Resend Verificado</span></p>

  <form id="f">
    <label for="to">Destinatario (Para)</label>
    <input id="to" name="to" value="hpbusqueda@gmail.com" required placeholder="correo@ejemplo.com">

    <label for="subject">Asunto</label>
    <input id="subject" name="subject" value="Prueba oficial desde menorprecio.com.ar" required>

    <label for="text">Mensaje</label>
    <textarea id="text" name="text" rows="5" required>Hola! Este correo fue enviado exitosamente desde hola@menorprecio.com.ar a traves del Worker con Resend verificado.</textarea>

    <button type="submit" id="btn">Enviar correo</button>
  </form>

  <pre id="out" hidden></pre>

  <script>
    const form = document.getElementById("f");
    const out = document.getElementById("out");
    const btn = document.getElementById("btn");

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      btn.disabled = true;
      btn.textContent = "Enviando...";
      out.hidden = false;
      out.textContent = "Enviando correo...";

      const body = Object.fromEntries(new FormData(form));
      try {
        const res = await fetch("/send", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify(body),
        });
        const data = await res.json();
        out.textContent = JSON.stringify(data, null, 2);
      } catch (err) {
        out.textContent = "Error: " + err.message;
      } finally {
        btn.disabled = false;
        btn.textContent = "Enviar correo";
      }
    });
  </script>
</body>
</html>`;
}
