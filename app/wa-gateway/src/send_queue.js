const DEFAULT_RETRIES = 3;
const RETRY_DELAYS_MS = [1000, 3000, 6000];

const queue = [];
let running = false;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Normalisasi nomor/JID ke format Baileys (@s.whatsapp.net / @g.us / @lid)
 */
function toJid(id) {
    if (!id) return '';
    const raw = String(id).trim();
    if (!raw) return '';
    if (raw.endsWith('@c.us')) return raw.replace(/@c\.us$/, '@s.whatsapp.net');
    if (!raw.includes('@')) return `${raw.replace(/\D/g, '')}@s.whatsapp.net`;
    return raw;
}

const enqueueSend = (task, options = {}) =>
    new Promise((resolve, reject) => {
        queue.push({ task, options, resolve, reject });
        processQueue();
    });

const processQueue = async () => {
    if (running) return;
    running = true;

    while (queue.length > 0) {
        const { task, options, resolve, reject } = queue.shift();
        let attempts = 0;
        const maxRetries =
            typeof options.retries === 'number' ? options.retries : DEFAULT_RETRIES;

        while (true) {
            try {
                const result = await task();
                resolve(result);
                break;
            } catch (err) {
                attempts += 1;
                if (attempts > maxRetries) {
                    reject(err);
                    break;
                }
                const delay =
                    RETRY_DELAYS_MS[Math.min(attempts - 1, RETRY_DELAYS_MS.length - 1)];
                await sleep(delay);
            }
        }
    }

    running = false;
};

const safeSend = (sock, to, payload, sendOpts, queueOpts = {}) => {
    const targetJid = toJid(to);
    if (!targetJid || targetJid.includes('status@broadcast')) {
        return Promise.resolve({ blocked: true, reason: 'status@broadcast' });
    }
    return enqueueSend(() => sock.sendMessage(targetJid, payload, sendOpts), queueOpts);
};

module.exports = {
    toJid,
    enqueueSend,
    safeSend
};
