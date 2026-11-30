package com.feisalk.walkmanskin;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.media.AudioManager;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.SeekBar;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * Binds the live Sony MediaSession and drives the CassetteView.
 *
 * Position: the Sony session reports position 0 at all times, so the skin keeps
 * its own clock: reset on track change, advanced only while the state is
 * PLAYING. If a player ever reports a real position, that wins.
 *
 * Transport: prev / play-pause / next through the session's TransportControls;
 * a button is hidden when the session doesn't offer that action. No seek bar:
 * the Sony session has no SEEK_TO. Volume is STREAM_MUSIC.
 *
 * PC-pushed info (Hi-Res, favorite, playlists) is read from
 * <external files dir>/index.json, written by src/walkman_skin_index.py. The app
 * can read its own external files dir without any storage permission.
 */
public class MainActivity extends Activity implements SensorEventListener {

    static final String TAG = "WALKMANSKIN";
    static final String SONY = "com.sony.walkman.highresmediaplayer";

    private CassetteView cassette;
    private Button grant, prev, play, next;
    private SeekBar volume;
    private MediaSessionManager msm;
    private ComponentName listener;
    private MediaController sony;
    private AudioManager audio;
    private SensorManager sensors;

    private String trackKey = "";
    private long clockMs = 0, anchor = 0;
    private boolean playing = false;
    private JSONObject index;
    private long indexStamp = -1;

    private final MediaController.Callback cb = new MediaController.Callback() {
        public void onMetadataChanged(MediaMetadata m) { push(); }
        public void onPlaybackStateChanged(PlaybackState s) { push(); }
        public void onSessionDestroyed() { sony = null; bind(); }
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        msm = getSystemService(MediaSessionManager.class);
        audio = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        sensors = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        listener = new ComponentName(this, SonyListener.class);

        FrameLayout root = new FrameLayout(this);
        cassette = new CassetteView(this);
        root.addView(cassette, new FrameLayout.LayoutParams(-1, -1));

        grant = new Button(this);
        grant.setText("Grant notification access");
        grant.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
            }
        });
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(-2, -2);
        lp.gravity = Gravity.CENTER;
        root.addView(grant, lp);

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.VERTICAL);
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER);
        prev = button("⏮", row);
        play = button("▶", row);
        next = button("⏭", row);
        prev.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { if (sony != null) sony.getTransportControls().skipToPrevious(); }
        });
        next.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { if (sony != null) sony.getTransportControls().skipToNext(); }
        });
        play.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (sony == null) return;
                if (playing) sony.getTransportControls().pause(); else sony.getTransportControls().play();
            }
        });
        bar.addView(row);
        volume = new SeekBar(this);
        volume.setMax(audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC));
        volume.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar s, int v, boolean user) {
                if (user) audio.setStreamVolume(AudioManager.STREAM_MUSIC, v, 0);
            }
            public void onStartTrackingTouch(SeekBar s) {}
            public void onStopTrackingTouch(SeekBar s) {}
        });
        LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(-1, -2);
        vlp.setMargins(48, 8, 48, 24);
        bar.addView(volume, vlp);
        FrameLayout.LayoutParams blp = new FrameLayout.LayoutParams(-1, -2);
        blp.gravity = Gravity.BOTTOM;
        root.addView(bar, blp);

        setContentView(root);
    }

    private Button button(String text, LinearLayout row) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextSize(22);
        row.addView(b, new LinearLayout.LayoutParams(180, -2));
        return b;
    }

    @Override
    protected void onResume() {
        super.onResume();
        volume.setProgress(audio.getStreamVolume(AudioManager.STREAM_MUSIC));
        Sensor acc = sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if (acc != null) sensors.registerListener(this, acc, SensorManager.SENSOR_DELAY_UI);
        bind();
    }

    @Override
    protected void onPause() {
        super.onPause();
        sensors.unregisterListener(this);
        if (sony != null) sony.unregisterCallback(cb);
    }

    public void onSensorChanged(SensorEvent e) {
        cassette.setTilt(Math.max(-1f, Math.min(1f, e.values[0] / 6f)));   // gloss parallax
    }

    public void onAccuracyChanged(Sensor s, int a) {}

    /** Find the Sony controller, register for updates, push current state. */
    private void bind() {
        try {
            List<MediaController> list = msm.getActiveSessions(listener);
            grant.setVisibility(View.GONE);
            MediaController found = null;
            for (MediaController c : list) {
                if (SONY.equals(c.getPackageName())) { found = c; break; }
            }
            if (found == null && !list.isEmpty()) found = list.get(0); // any player, dev convenience
            if (found != sony) {
                if (sony != null) sony.unregisterCallback(cb);
                sony = found;
                if (sony != null) sony.registerCallback(cb);
            }
            push();
        } catch (SecurityException e) {
            grant.setVisibility(View.VISIBLE);
            Log.i(TAG, "not granted: " + e.getMessage());
        }
    }

    private void push() {
        if (sony == null) return;
        MediaMetadata m = sony.getMetadata();
        PlaybackState ps = sony.getPlaybackState();
        if (m == null) return;

        Bitmap art = m.getBitmap(MediaMetadata.METADATA_KEY_ART);
        if (art == null) art = m.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART);
        String title = m.getString(MediaMetadata.METADATA_KEY_TITLE);
        String artist = m.getString(MediaMetadata.METADATA_KEY_ARTIST);
        String album = m.getString(MediaMetadata.METADATA_KEY_ALBUM);
        long dur = m.getLong(MediaMetadata.METADATA_KEY_DURATION);

        // self-clock (M3)
        long now = SystemClock.elapsedRealtime();
        String key = title + "|" + artist + "|" + album;
        if (!key.equals(trackKey)) { trackKey = key; clockMs = 0; anchor = now; }
        if (playing) clockMs += now - anchor;
        anchor = now;
        playing = ps != null && ps.getState() == PlaybackState.STATE_PLAYING;
        if (ps != null && ps.getPosition() > 0) clockMs = ps.getPosition();   // a real position wins

        String albumKey = (artist == null ? "" : artist) + "|" + (album == null ? "" : album);
        cassette.setTrack(art, title, artist, albumKey, dur);
        cassette.setClock(clockMs, playing);
        showInfo(artist, title);

        long actions = ps != null ? ps.getActions() : 0;
        prev.setVisibility((actions & PlaybackState.ACTION_SKIP_TO_PREVIOUS) != 0 ? View.VISIBLE : View.GONE);
        next.setVisibility((actions & PlaybackState.ACTION_SKIP_TO_NEXT) != 0 ? View.VISIBLE : View.GONE);
        play.setText(playing ? "⏸" : "▶");
    }

    /** Hi-Res / favorite / playlists for this track from the PC-pushed index (M4). */
    private void showInfo(String artist, String title) {
        try {
            File f = new File(getExternalFilesDir(null), "index.json");
            if (f.lastModified() != indexStamp) {
                indexStamp = f.lastModified();
                byte[] buf = new byte[(int) f.length()];
                FileInputStream in = new FileInputStream(f);
                int off = 0;
                while (off < buf.length) { int n = in.read(buf, off, buf.length - off); if (n < 0) break; off += n; }
                in.close();
                index = new JSONObject(new String(buf, StandardCharsets.UTF_8));
            }
            JSONObject t = index.optJSONObject(((artist == null ? "" : artist) + "|" + (title == null ? "" : title))
                    .toLowerCase(java.util.Locale.ROOT));
            if (t == null) { cassette.setInfo("", false, false, ""); return; }
            JSONArray pl = t.optJSONArray("pl");
            StringBuilder s = new StringBuilder();
            for (int i = 0; pl != null && i < pl.length(); i++) s.append(i > 0 ? ", " : "").append(pl.optString(i));
            cassette.setInfo(t.optString("q"), t.optBoolean("hr"), t.optBoolean("fav"), s.toString());
        } catch (Exception e) {
            cassette.setInfo("", false, false, "");   // no index yet: the skin still works without it
        }
    }
}
