process.env.TZ = 'Asia/Jakarta';

const express = require('express');
const axios = require('axios');
const pino = require('pino');
const qrcode = require('qrcode-terminal');
const {
    default: makeWASocket,
    useMultiFileAuthState,
    DisconnectReason,
    fetchLatestBaileysVersion,
    Browsers
} = require('@whiskeysockets/baileys');
const { toJid, safeSend } = require('./send_queue');

const PORT = parseInt(process.env.PORT || '3001', 10);
const SESSION_DIR = process.env.SESSION_DIR || '/app/auth_info_baileys';
const SHION_API_URL = (process.env.SHION_API_URL || 'http://shion-api:8000').replace(/\/+$/, '');

let sock = null;
let connectionState = 'connecting';
let isWaConnected = false;
let isShuttingDown = false;
let reconnectTimer = null;
const startedAt = Date.now();

function unwrapMessageContent(message) {
    if (!message || typeof message !== 'object') return null;
    if (message.ephemeralMessage?.message) return unwrapMessageContent(message.ephemeralMessage.message);
    if (message.viewOnceMessage?.message) return unwrapMessageContent(message.viewOnceMessage.message);
    if (message.viewOnceMessageV2?.message) return unwrapMessageContent(message.viewOnceMessageV2.message);
    if (message.documentWithCaptionMessage?.message) return unwrapMessageContent(message.documentWithCaptionMessage.message);
    return message;
}

function extractMessageText(message) {
    const msg = unwrapMessageContent(message);
    if (!msg) return '';
    return (
        msg.conversation ||
        msg.extendedTextMessage?.text ||
        msg.imageMessage?.caption ||
        msg.videoMessage?.caption ||
        msg.documentMessage?.caption ||
        msg.buttonsResponseMessage?.selectedButtonId ||
        msg.listResponseMessage?.singleSelectReply?.selectedRowId ||
        msg.templateButtonReplyMessage?.selectedId ||
        ''
    );
}

function extractContextInfo(message) {
    const msg = unwrapMessageContent(message);
    if (!msg) return null;
    return (
        msg.extendedTextMessage?.contextInfo ||
        msg.imageMessage?.contextInfo ||
        msg.videoMessage?.contextInfo ||
        msg.documentMessage?.contextInfo ||
        null
    );
}

async function startBaileys() {
    if (isShuttingDown) return;

    const { state, saveCreds } = await useMultiFileAuthState(SESSION_DIR);
    const { version } = await fetchLatestBaileysVersion().catch(() => ({ version: [2, 3000, 1015901307] }));

    sock = makeWASocket({
        version,
        auth: state,
        logger: pino({ level: 'silent' }),
        browser: Browsers.ubuntu('Chrome'),
        printQRInTerminal: false,
        syncFullHistory: false,
        markOnlineOnConnect: false,
        shouldIgnoreJid: (jid) => !jid || jid === 'status@broadcast' || jid.endsWith('@newsletter') || jid.endsWith('@broadcast')
    });

    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('connection.update', (update) => {
        const { connection, lastDisconnect, qr } = update;

        if (qr) {
            qrcode.generate(qr, { small: true });
            console.log('[wa-gateway] Scan QR code above to authenticate.');
        }

        if (connection) {
            connectionState = connection;
        }

        if (connection === 'open') {
            isWaConnected = true;
            console.log('[wa-gateway] Baileys WhatsApp connection OPEN.');
        }

        if (connection === 'close') {
            isWaConnected = false;
            const statusCode = lastDisconnect?.error?.output?.statusCode;
            const shouldReconnect = !isShuttingDown && statusCode !== DisconnectReason.loggedOut;
            console.warn('[wa-gateway] Connection closed:', lastDisconnect?.error?.message || statusCode || 'unknown');

            if (shouldReconnect) {
                reconnectTimer = setTimeout(() => {
                    startBaileys().catch((err) => console.error('[wa-gateway] Reconnect failed:', err.message));
                }, 3000);
            } else if (statusCode === DisconnectReason.loggedOut) {
                console.error('[wa-gateway] Logged out. Clear SESSION_DIR and re-scan QR.');
            }
        }
    });

    sock.ev.on('messages.upsert', async ({ messages, type }) => {
        if (type !== 'notify' || !Array.isArray(messages)) return;

        for (const rawMsg of messages) {
            if (!rawMsg?.key || rawMsg.key.fromMe) continue;
            const remoteJid = rawMsg.key.remoteJid;
            if (!remoteJid || remoteJid === 'status@broadcast' || remoteJid.endsWith('@newsletter') || remoteJid.endsWith('@broadcast') || !rawMsg.message) continue;

            const isGroup = remoteJid.endsWith('@g.us');
            const senderJid = rawMsg.key.participant || remoteJid;
            const senderNumber = senderJid.split('@')[0].split(':')[0].replace(/\D/g, '');
            const text = extractMessageText(rawMsg.message).trim();
            if (!text) continue; // Abaikan stiker, reaksi, foto tanpa caption, protocolMessage, dll.
            const safeText = text.slice(0, 4000);
            const contextInfo = extractContextInfo(rawMsg.message);
            const mentionedIds = contextInfo?.mentionedJid || [];

            const botIds = new Set([
                (sock.user?.id || '').split('@')[0].split(':')[0],
                (sock.user?.lid || '').split('@')[0].split(':')[0]
            ].filter(Boolean));

            const isTagged = mentionedIds.some((jid) => botIds.has(jid.split('@')[0].split(':')[0])) ||
                Array.from(botIds).some((id) => text.includes('@' + id));
            const quotedParticipant = (contextInfo?.participant || '').split('@')[0].split(':')[0];
            const isReplyToBot = Boolean(contextInfo?.quotedMessage) && botIds.has(quotedParticipant);

            let groupName = null;
            if (isGroup) {
                const meta = await sock.groupMetadata(remoteJid).catch(() => null);
                groupName = meta?.subject || null;
            }

            try {
                const res = await axios.post(
                    `${SHION_API_URL}/webhook/message`,
                    {
                        chat_id: remoteJid,
                        is_group: isGroup,
                        group_name: groupName,
                        sender_jid: senderJid,
                        sender_number: senderNumber,
                        push_name: rawMsg.pushName || '',
                        text: safeText,
                        is_tagged: isTagged,
                        is_reply_to_bot: isReplyToBot,
                        mentioned_ids: mentionedIds,
                        message_id: rawMsg.key.id || ''
                    },
                    { timeout: 120000 }
                );

                const data = res.data || {};
                if (data.reply) {
                    const payload = { text: String(data.reply) };
                    if (Array.isArray(data.mentions) && data.mentions.length > 0) {
                        payload.mentions = data.mentions.map(toJid).filter(Boolean);
                    }
                    await safeSend(sock, remoteJid, payload, { quoted: rawMsg });
                }

                if (data.document && data.document.base64) {
                    const buffer = Buffer.from(data.document.base64, 'base64');
                    await safeSend(
                        sock,
                        remoteJid,
                        {
                            document: buffer,
                            mimetype: data.document.mimetype || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                            fileName: data.document.file_name || 'rekap.xlsx',
                            caption: data.document.caption || ''
                        },
                        { quoted: rawMsg }
                    );
                }
            } catch (err) {
                console.error('[wa-gateway] Forward to shion-api failed:', err.message);
            }
        }
    });

    sock.ev.on('group-participants.update', async (update) => {
        try {
            if (update.action !== 'add') return;
            const botIds = [
                (sock.user?.id || '').split('@')[0].split(':')[0],
                (sock.user?.lid || '').split('@')[0].split(':')[0]
            ].filter(Boolean);

            const isBotAdded = (update.participants || []).some((pId) => {
                const cleanP = String(pId).split('@')[0].split(':')[0];
                return botIds.some((b) => b === cleanP || cleanP.includes(b) || b.includes(cleanP));
            });

            if (isBotAdded) {
                await new Promise((r) => setTimeout(r, 1500));
                await safeSend(sock, update.id, {
                    text: '👋 *Halo Semuanya!*\n\nSaya adalah asisten AI & Reminder Akademik S1 Kecerdasan Artifisial.\n\nKetik *menu* untuk melihat fitur atau ketik *set kelas <nama_kelas>* untuk menghubungkan grup ini.'
                });
            }
        } catch (err) {
            console.error('[wa-gateway] group-participants.update error:', err.message);
        }
    });
}

// --- EXPRESS HTTP SERVER ---
const app = express();
app.use(express.json({ limit: '15mb' }));

// Liveness Probe
app.get('/healthz', (_req, res) => {
    if (isShuttingDown) {
        return res.status(503).json({ status: 'shutting_down', service: 'wa-gateway' });
    }
    return res.status(200).json({
        status: 'ok',
        service: 'wa-gateway',
        uptime_seconds: Math.floor((Date.now() - startedAt) / 1000)
    });
});

// Readiness Probe
app.get('/readyz', (_req, res) => {
    if (isShuttingDown) {
        return res.status(503).json({ status: 'shutting_down', wa_connected: false });
    }
    if (isWaConnected && sock) {
        return res.status(200).json({
            status: 'ready',
            wa_connected: true,
            connection_state: connectionState,
            user_id: sock.user?.id || null
        });
    }
    return res.status(503).json({
        status: 'not_ready',
        wa_connected: false,
        connection_state: connectionState
    });
});

// Outbound Text Message
app.post('/send', async (req, res) => {
    if (!sock || !isWaConnected) {
        return res.status(503).json({ ok: false, error: 'WhatsApp socket not connected' });
    }
    const { to, text, mentions } = req.body || {};
    if (!to || !text) {
        return res.status(400).json({ ok: false, error: 'Fields "to" and "text" are required' });
    }
    try {
        const payload = { text: String(text) };
        if (Array.isArray(mentions) && mentions.length > 0) {
            payload.mentions = mentions.map(toJid).filter(Boolean);
        }
        const result = await safeSend(sock, to, payload);
        return res.status(200).json({ ok: true, result });
    } catch (err) {
        return res.status(500).json({ ok: false, error: err.message });
    }
});

// Outbound Document (e.g. Excel Presensi)
app.post('/send-document', async (req, res) => {
    if (!sock || !isWaConnected) {
        return res.status(503).json({ ok: false, error: 'WhatsApp socket not connected' });
    }
    const { to, base64, mimetype, file_name, caption } = req.body || {};
    if (!to || !base64) {
        return res.status(400).json({ ok: false, error: 'Fields "to" and "base64" are required' });
    }
    try {
        const buffer = Buffer.from(base64, 'base64');
        const result = await safeSend(sock, to, {
            document: buffer,
            mimetype: mimetype || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            fileName: file_name || 'document.xlsx',
            caption: caption || ''
        });
        return res.status(200).json({ ok: true, result });
    } catch (err) {
        return res.status(500).json({ ok: false, error: err.message });
    }
});

// List Participating Groups
app.get('/groups', async (_req, res) => {
    if (!sock || !isWaConnected) {
        return res.status(503).json({ ok: false, error: 'WhatsApp socket not connected' });
    }
    try {
        const groups = await sock.groupFetchAllParticipating();
        const list = Object.values(groups).map((g) => ({
            id: g.id,
            subject: g.subject || '',
            participants: (g.participants || []).map((p) => ({
                id: p.id,
                admin: p.admin || null
            }))
        }));
        return res.status(200).json({ ok: true, groups: list });
    } catch (err) {
        return res.status(500).json({ ok: false, error: err.message });
    }
});

// Leave Group (untuk proteksi audit admin)
app.post('/groups/:jid/leave', async (req, res) => {
    if (!sock || !isWaConnected) {
        return res.status(503).json({ ok: false, error: 'WhatsApp socket not connected' });
    }
    try {
        await sock.groupLeave(toJid(req.params.jid));
        return res.status(200).json({ ok: true });
    } catch (err) {
        return res.status(500).json({ ok: false, error: err.message });
    }
});

const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`[wa-gateway] HTTP server listening on port ${PORT} (SESSION_DIR=${SESSION_DIR})`);
    startBaileys().catch((err) => console.error('[wa-gateway] Failed to start Baileys:', err.message));
});

// --- GRACEFUL SHUTDOWN (SIGTERM / SIGINT) ---
async function gracefulShutdown(signal) {
    if (isShuttingDown) return;
    isShuttingDown = true;
    isWaConnected = false;
    connectionState = 'shutting_down';
    console.log(`[wa-gateway] Received ${signal}. Starting graceful shutdown...`);

    if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
    }

    const forceExitTimer = setTimeout(() => {
        console.error('[wa-gateway] Force exiting after 10s shutdown timeout.');
        process.exit(1);
    }, 10000);
    forceExitTimer.unref();

    try {
        if (sock) {
            sock.end(undefined);
            console.log('[wa-gateway] Baileys socket closed.');
        }
    } catch (err) {
        console.error('[wa-gateway] Error closing Baileys socket:', err.message);
    }

    server.close(() => {
        console.log('[wa-gateway] HTTP server closed. Exiting cleanly.');
        clearTimeout(forceExitTimer);
        process.exit(0);
    });
}

process.on('SIGTERM', () => gracefulShutdown('SIGTERM'));
process.on('SIGINT', () => gracefulShutdown('SIGINT'));
