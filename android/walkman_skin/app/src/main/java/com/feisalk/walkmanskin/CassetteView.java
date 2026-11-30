package com.feisalk.walkmanskin;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.os.SystemClock;
import android.view.View;

import java.util.Random;

/**
 * Album-tinted translucent cassette, drawn procedurally: bevelled glossy shell,
 * paper label carrying the cover art, recessed reel wells with tape packs,
 * toothed hubs, tape window and screws. Colour from the cover; translucency a
 * per-album seeded roll (the PC inspector computes the same pair, see
 * library_index.cassette_identity).
 *
 * M3: the tape winds left -> right from a self-clocked position (the Sony
 *     session always reports position 0), reels spin at constant linear tape
 *     speed, so the emptier reel turns faster. Pause eases to a stop.
 * M4: HR badge, favorite star and playlist line from the PC-pushed index;
 *     spin-only (no winding) when a track reports no duration.
 * M5: shell colour crossfades on album change, a slow sheen sweeps the shell
 *     while playing, seeded glitter on some albums, tilt parallax on the gloss.
 */
public class CassetteView extends View {

    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r = new RectF();

    private ColorExtract col = ColorExtract.silver(), prevCol = ColorExtract.silver();
    private float shellAlpha = 0.80f, prevAlpha = 0.80f;
    private long fadeStart = 0;
    private static final long FADE_MS = 400;
    private Bitmap art;
    private String albumKey = "\u0000";
    private String title = "", artist = "";
    private boolean glitter = false;
    private long glitterSeed = 0;

    // playback clock (M3)
    private long durationMs = 0, clockMs = 0, clockAt = 0;
    private boolean playing = false;
    private float spin = 0f;            // 0 = stopped .. 1 = full speed (eased)
    private float angleL = 0f, angleR = 0f;
    private long lastFrame = 0;

    // M4 info + M5 tilt
    private String quality = "", playlists = "";
    private boolean hires = false, favorite = false;
    private float tilt = 0f;

    private static final int CREAM = 0xFFE9E2CE;
    private static final int TAPE = 0xFF3A2A1E;
    private static final int TAPE_HI = 0xFF5C4631;
    private static final int GOLD = 0xFFD9B45A;

    public CassetteView(Context c) {
        super(c);
        setLayerType(LAYER_TYPE_SOFTWARE, null); // for shadow layers
    }

    /** Track identity + art. Restarts the crossfade when the album changes. */
    public void setTrack(Bitmap art, String title, String artist, String albumKey, long durationMs) {
        this.art = art;
        this.title = title == null ? "" : title;
        this.artist = artist == null ? "" : artist;
        this.durationMs = Math.max(0, durationMs);
        if (!albumKey.equals(this.albumKey)) {
            prevCol = col;
            prevAlpha = shellAlpha;
            fadeStart = SystemClock.uptimeMillis();
            this.albumKey = albumKey;
            this.col = ColorExtract.from(art);
            Random rnd = new Random(albumKey.hashCode());
            this.shellAlpha = 0.66f + rnd.nextFloat() * (0.90f - 0.66f);
            this.glitter = rnd.nextFloat() < 0.15f;     // ~1 album in 7 gets glitter
            this.glitterSeed = rnd.nextLong();
        }
        kick();
    }

    /** Position in ms as of now, and whether it is advancing. */
    public void setClock(long positionMs, boolean playing) {
        this.clockMs = positionMs;
        this.clockAt = SystemClock.uptimeMillis();
        this.playing = playing;
        kick();
    }

    public void setInfo(String quality, boolean hires, boolean favorite, String playlists) {
        this.quality = quality == null ? "" : quality;
        this.hires = hires;
        this.favorite = favorite;
        this.playlists = playlists == null ? "" : playlists;
        invalidate();
    }

    public void setTilt(float t) {
        if (Math.abs(t - tilt) > 0.01f) { tilt = t; invalidate(); }
    }

    public long positionMs() {
        long pos = clockMs + (playing ? SystemClock.uptimeMillis() - clockAt : 0);
        return durationMs > 0 ? Math.min(pos, durationMs) : pos;
    }

    private void kick() {
        lastFrame = 0;
        postInvalidateOnAnimation();
    }

    @Override
    protected void onDraw(Canvas cv) {
        long now = SystemClock.uptimeMillis();
        float dt = lastFrame == 0 ? 0f : Math.min(0.1f, (now - lastFrame) / 1000f);
        lastFrame = now;
        float target = playing ? 1f : 0f;
        spin += (target - spin) * Math.min(1f, dt / 0.3f * 3f);   // ~300 ms ease
        if (Math.abs(target - spin) < 0.002f) spin = target;
        float fade = Math.min(1f, (now - fadeStart) / (float) FADE_MS);
        boolean wind = durationMs > 0;
        float progress = wind ? positionMs() / (float) durationMs : 0.5f;   // spin-only: packs stay even

        int W = getWidth(), H = getHeight();
        cv.drawColor(0xFF121417);

        float cw = W * 0.92f;
        float ch = cw / 1.6f;
        if (ch > H * 0.55f) { ch = H * 0.55f; cw = ch * 1.6f; }
        float left = (W - cw) / 2f, top = (H - ch) / 2f - H * 0.08f;
        r.set(left, top, left + cw, top + ch);
        float rad = ch * 0.06f;

        int shellCol = blend(prevCol.shell, col.shell, fade);
        float alpha = prevAlpha + (shellAlpha - prevAlpha) * fade;

        // --- drop shadow ---
        p.setStyle(Paint.Style.FILL);
        p.setColor(0xFF000000);
        p.setShadowLayer(ch * 0.06f, 0, ch * 0.03f, 0xDD000000);
        cv.drawRoundRect(r, rad, rad, p);
        p.clearShadowLayer();

        // --- shell body: vertical tint gradient over dark bg => tinted plastic ---
        int shellTop = withAlpha(ColorExtract.shade(shellCol, 1.25f), alpha);
        int shellBot = withAlpha(ColorExtract.shade(shellCol, 0.70f), Math.min(1f, alpha + 0.08f));
        p.setShader(new LinearGradient(0, r.top, 0, r.bottom, shellTop, shellBot, Shader.TileMode.CLAMP));
        cv.drawRoundRect(r, rad, rad, p);
        p.setShader(null);

        int save = cv.save();
        Path shellClip = new Path();
        shellClip.addRoundRect(r, rad, rad, Path.Direction.CW);
        cv.clipPath(shellClip);
        p.setColor(0x10000000);
        p.setStrokeWidth(1f);
        for (float y = r.top; y < r.bottom; y += 4f) cv.drawLine(r.left, y, r.right, y, p);
        // diagonal gloss, nudged by device tilt (M5 parallax)
        float gx = tilt * cw * 0.15f;
        p.setShader(new LinearGradient(r.left + gx, r.top, r.left + gx + cw * 0.6f, r.top + ch * 0.9f,
                new int[]{0x33FFFFFF, 0x00FFFFFF, 0x0CFFFFFF}, new float[]{0f, 0.45f, 1f}, Shader.TileMode.CLAMP));
        cv.drawRect(r, p);
        // slow sheen band sweeping across while playing (M5)
        if (spin > 0.01f) {
            float t = (now % 8000) / 8000f;
            float sx = r.left - cw * 0.4f + t * cw * 1.8f;
            int a = (int) (0x26 * spin);
            p.setShader(new LinearGradient(sx, r.top, sx + cw * 0.25f, r.bottom,
                    new int[]{0x00FFFFFF, (a << 24) | 0xFFFFFF, 0x00FFFFFF}, null, Shader.TileMode.CLAMP));
            cv.drawRect(r, p);
        }
        p.setShader(null);
        if (glitter) {   // sparse specular speckle, fixed per album
            Random g = new Random(glitterSeed);
            for (int i = 0; i < 90; i++) {
                float x = r.left + g.nextFloat() * cw, y = r.top + g.nextFloat() * ch;
                p.setColor(withAlpha(0xFFFFFF, 0.25f + 0.5f * g.nextFloat()));
                cv.drawCircle(x, y, 0.6f + g.nextFloat() * 1.4f, p);
            }
        }
        cv.restoreToCount(save);

        // inner bevel
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2f, ch * 0.012f));
        p.setColor(0x33FFFFFF);
        RectF inner = new RectF(r); inner.inset(ch * 0.015f, ch * 0.015f);
        cv.drawRoundRect(inner, rad * 0.8f, rad * 0.8f, p);
        p.setColor(0x33000000);
        RectF outer = new RectF(r); outer.inset(-1, -1);
        cv.drawRoundRect(outer, rad, rad, p);
        p.setStyle(Paint.Style.FILL);

        // --- paper label carrying the album art ---
        float border = ch * 0.085f;
        RectF label = new RectF(r.left + border, r.top + border * 0.8f, r.right - border, r.bottom - border);
        float lrad = rad * 0.6f;
        p.setColor(withAlpha(blend(prevCol.label, col.label, fade), 0.97f));
        cv.drawRoundRect(label, lrad, lrad, p);
        if (art != null) {
            save = cv.save();
            Path lc = new Path();
            lc.addRoundRect(label, lrad, lrad, Path.Direction.CW);
            cv.clipPath(lc);
            Matrix m = new Matrix();
            float s = Math.max(label.width() / art.getWidth(), label.height() / art.getHeight());
            m.setScale(s, s);
            m.postTranslate(label.centerX() - art.getWidth() * s / 2f,
                    label.centerY() - art.getHeight() * s / 2f);
            BitmapShader bs = new BitmapShader(art, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
            bs.setLocalMatrix(m);
            p.setShader(bs);
            p.setAlpha((int) (255 * fade));
            cv.drawRect(label, p);
            p.setAlpha(255);
            p.setShader(null);
            p.setShader(new LinearGradient(0, label.bottom - ch * 0.26f, 0, label.bottom,
                    0x00000000, 0xCC000000, Shader.TileMode.CLAMP));
            cv.drawRect(label.left, label.bottom - ch * 0.26f, label.right, label.bottom, p);
            p.setShader(null);
            cv.restoreToCount(save);
        }

        // reels: constant linear tape speed => angular speed ~ 1 / pack radius
        float cx = r.centerX();
        float reelY = r.top + ch * 0.46f;
        float reelDX = cw * 0.23f;
        float lx = cx - reelDX, rx = cx + reelDX;
        float wellR = ch * 0.21f;
        float hubR = ch * 0.052f;
        float packMin = hubR * 1.45f, packMax = ch * 0.185f;
        float packL = lerp(packMin, packMax, 1f - progress);
        float packR = lerp(packMin, packMax, progress);
        float tapeSpeed = packMax * 1.6f;   // px per second at the pack edge
        angleL += dt * spin * tapeSpeed / packL;
        angleR += dt * spin * tapeSpeed / packR;

        drawTapeWindow(cv, cx, reelY, wellR, ch);
        drawReel(cv, lx, reelY, wellR, packL, hubR, angleL);
        drawReel(cv, rx, reelY, wellR, packR, hubR, angleR);

        float sx = ch * 0.055f;
        drawScrew(cv, r.left + sx * 1.2f, r.top + sx * 1.0f, sx * 0.5f);
        drawScrew(cv, r.right - sx * 1.2f, r.top + sx * 1.0f, sx * 0.5f);
        drawScrew(cv, r.left + sx * 1.2f, r.bottom - sx * 1.0f, sx * 0.5f);
        drawScrew(cv, r.right - sx * 1.2f, r.bottom - sx * 1.0f, sx * 0.5f);

        // HR badge + favorite star (M4), top-right inside the shell
        float by = r.top + ch * 0.12f, bx = r.right - ch * 0.16f;
        if (hires) {
            RectF pill = new RectF(bx - ch * 0.15f, by - ch * 0.055f, bx + ch * 0.05f, by + ch * 0.055f);
            p.setColor(GOLD);
            cv.drawRoundRect(pill, ch * 0.03f, ch * 0.03f, p);
            p.setColor(0xFF1A1408);
            p.setTextAlign(Paint.Align.CENTER);
            p.setFakeBoldText(true);
            p.setTextSize(ch * 0.065f);
            cv.drawText("HR", pill.centerX(), pill.centerY() + ch * 0.023f, p);
            p.setFakeBoldText(false);
            bx = pill.left - ch * 0.08f;
        }
        if (favorite) {
            p.setColor(GOLD);
            p.setTextAlign(Paint.Align.CENTER);
            p.setTextSize(ch * 0.10f);
            cv.drawText("★", bx, by + ch * 0.035f, p);
        }

        // title / artist on the label band
        p.setColor(0xFFFFFFFF);
        p.setTextAlign(Paint.Align.CENTER);
        p.setFakeBoldText(true);
        p.setTextSize(ch * 0.085f);
        cv.drawText(ellip(title, 26), cx, label.bottom - ch * 0.10f, p);
        p.setFakeBoldText(false);
        p.setColor(0xCCFFFFFF);
        p.setTextSize(ch * 0.068f);
        cv.drawText(ellip(artist, 30), cx, label.bottom - ch * 0.03f, p);

        // below the shell: elapsed / total, quality, playlists
        p.setColor(0xFF8C939B);
        p.setTextSize(ch * 0.06f);
        long pos = positionMs();
        String time = fmt(pos) + (wind ? " / " + fmt(durationMs) : "") + (quality.isEmpty() ? "" : "   ·   " + quality);
        cv.drawText(time, cx, r.bottom + ch * 0.13f, p);
        if (!playlists.isEmpty()) cv.drawText(ellip("In: " + playlists, 48), cx, r.bottom + ch * 0.22f, p);

        if (spin > 0f || fade < 1f || playing) postInvalidateOnAnimation();
    }

    private void drawReel(Canvas cv, float x, float y, float wellR, float packR, float hubR, float angle) {
        p.setShader(new RadialGradient(x, y, wellR, 0xFF0C0E10, 0xFF26211C, Shader.TileMode.CLAMP));
        cv.drawCircle(x, y, wellR, p);
        p.setShader(null);

        p.setColor(TAPE);
        cv.drawCircle(x, y, packR, p);
        p.setStyle(Paint.Style.STROKE);
        p.setColor(TAPE_HI);
        for (float rr = hubR * 1.5f; rr < packR; rr += Math.max(3f, packR * 0.12f)) {
            p.setStrokeWidth(1.5f);
            cv.drawCircle(x, y, rr, p);
        }
        p.setStrokeWidth(packR * 0.5f);
        p.setColor(0x22FFFFFF);
        cv.drawArc(new RectF(x - packR * 0.7f, y - packR * 0.7f, x + packR * 0.7f, y + packR * 0.7f),
                200, 80, false, p);
        p.setStyle(Paint.Style.FILL);

        float ringR = hubR * 1.5f;
        p.setColor(CREAM);
        cv.drawCircle(x, y, ringR, p);
        p.setColor(0xFFBDB49A);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(ringR * 0.22f);
        int teeth = 24;
        for (int i = 0; i < teeth; i++) {
            double a = Math.PI * 2 * i / teeth + angle;
            float r1 = ringR * 0.86f, r2 = ringR * 1.0f;
            cv.drawLine(x + (float) Math.cos(a) * r1, y + (float) Math.sin(a) * r1,
                    x + (float) Math.cos(a) * r2, y + (float) Math.sin(a) * r2, p);
        }
        p.setStyle(Paint.Style.FILL);

        p.setColor(0xFF17140F);
        cv.drawCircle(x, y, hubR, p);
        p.setColor(0xFFD8D2C4);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2.5f, hubR * 0.22f));
        for (int i = 0; i < 3; i++) {
            double a = Math.PI * 2 * i / 3 + angle;
            cv.drawLine(x, y, x + (float) Math.cos(a) * hubR * 0.9f, y + (float) Math.sin(a) * hubR * 0.9f, p);
        }
        p.setStyle(Paint.Style.FILL);
        p.setColor(0xFF2A251D);
        cv.drawCircle(x, y, hubR * 0.26f, p);
    }

    private void drawTapeWindow(Canvas cv, float cx, float cy, float wellR, float ch) {
        RectF w = new RectF(cx - wellR * 0.62f, cy - wellR * 0.95f, cx + wellR * 0.62f, cy + wellR * 0.95f);
        float wr = ch * 0.02f;
        p.setColor(0xDD14100C);
        cv.drawRoundRect(w, wr, wr, p);
        p.setColor(0x443A2A1E);
        p.setStrokeWidth(Math.max(2f, ch * 0.01f));
        p.setStyle(Paint.Style.STROKE);
        for (float y = w.top + 6; y < w.bottom; y += ch * 0.03f) cv.drawLine(w.left, y, w.right, y, p);
        p.setColor(0x88CFC6AE);
        p.setStrokeWidth(Math.max(1.5f, ch * 0.006f));
        cv.drawLine(cx, w.top + 4, cx, w.bottom - 4, p);
        for (float y = w.top + ch * 0.03f; y < w.bottom; y += ch * 0.045f)
            cv.drawLine(cx - wellR * 0.14f, y, cx + wellR * 0.14f, y, p);
        p.setStyle(Paint.Style.FILL);
    }

    private void drawScrew(Canvas cv, float x, float y, float rr) {
        p.setShader(new RadialGradient(x - rr * 0.3f, y - rr * 0.3f, rr * 1.4f,
                0xFFE8ECEF, 0xFF6C7278, Shader.TileMode.CLAMP));
        cv.drawCircle(x, y, rr, p);
        p.setShader(null);
        p.setColor(0x55000000);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(1.5f, rr * 0.18f));
        cv.drawLine(x - rr * 0.6f, y, x + rr * 0.6f, y, p);
        cv.drawLine(x, y - rr * 0.6f, x, y + rr * 0.6f, p);
        p.setStyle(Paint.Style.FILL);
    }

    static int blend(int a, int b, float t) {
        return Color.rgb((int) lerp(Color.red(a), Color.red(b), t), (int) lerp(Color.green(a), Color.green(b), t),
                (int) lerp(Color.blue(a), Color.blue(b), t));
    }

    static String fmt(long ms) {
        long s = ms / 1000;
        return (s / 60) + ":" + String.format(java.util.Locale.US, "%02d", s % 60);
    }

    static int withAlpha(int color, float a) {
        return (Math.round(Math.max(0f, Math.min(1f, a)) * 255) << 24) | (color & 0x00FFFFFF);
    }

    static float lerp(float a, float b, float t) { return a + (b - a) * t; }

    static String ellip(String s, int n) {
        return s.length() <= n ? s : s.substring(0, n - 1) + "…";
    }
}
