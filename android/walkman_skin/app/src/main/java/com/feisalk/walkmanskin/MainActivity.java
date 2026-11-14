package com.feisalk.walkmanskin;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.graphics.Bitmap;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;

import java.util.List;

/**
 * M2: binds the live Sony MediaSession (the M1 bridge) and feeds every
 * metadata/playback update into the album-tinted CassetteView. If notification
 * access isn't granted yet, shows a button to grant it.
 */
public class MainActivity extends Activity {

    static final String TAG = "WALKMANSKIN";
    static final String SONY = "com.sony.walkman.highresmediaplayer";

    private CassetteView cassette;
    private Button grant;
    private MediaSessionManager msm;
    private ComponentName listener;
    private MediaController sony;

    private final MediaController.Callback cb = new MediaController.Callback() {
        public void onMetadataChanged(MediaMetadata m) { push(); }
        public void onPlaybackStateChanged(PlaybackState s) { push(); }
        public void onSessionDestroyed() { sony = null; bind(); }
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        msm = getSystemService(MediaSessionManager.class);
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

        setContentView(root);
    }

    @Override
    protected void onResume() {
        super.onResume();
        bind();
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (sony != null) sony.unregisterCallback(cb);
    }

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
        long pos = ps != null ? ps.getPosition() : 0;
        float progress = dur > 0 ? (float) pos / dur : 0f;

        String albumKey = (artist == null ? "" : artist) + "|" + (album == null ? "" : album);
        cassette.update(art, title, artist, albumKey, progress);
    }
}
