package org.dynamiclock.companion;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.security.SecureRandom;

public final class MainActivity extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        int secure = android.view.WindowManager.LayoutParams.FLAG_SECURE;
        getWindow().setFlags(secure, secure);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int padding = Math.round(24 * getResources().getDisplayMetrics().density);
        layout.setPadding(padding, padding * 2, padding, padding);
        TextView intro = new TextView(this);
        intro.setTextSize(20);
        intro.setText("Dynamic Lock\n\nStart Bluetooth presence to let your Ubuntu laptop detect this phone nearby.");
        layout.addView(intro);
        String key = getSharedPreferences("private", MODE_PRIVATE).getString("key", null);
        if (key == null) {
            byte[] random = new byte[16];
            new SecureRandom().nextBytes(random);
            StringBuilder hex = new StringBuilder();
            for (byte value : random) hex.append(String.format(java.util.Locale.ROOT, "%02x", value & 255));
            key = hex.toString();
            getSharedPreferences("private", MODE_PRIVATE).edit().putString("key", key).apply();
        }
        final String setupKey = key;
        TextView secret = new TextView(this);
        Button reveal = new Button(this);
        reveal.setText("Show laptop setup key");
        reveal.setOnClickListener(view -> {
            boolean show = secret.length() == 0;
            secret.setText(show ? setupKey : "");
            reveal.setText(show ? "Hide laptop setup key" : "Show laptop setup key");
        });
        layout.addView(reveal);
        layout.addView(secret);
        Button start = new Button(this);
        start.setText("Start Bluetooth presence");
        start.setOnClickListener(view -> startPresence());
        layout.addView(start);
        Button stop = new Button(this);
        stop.setText("Stop Bluetooth presence");
        stop.setOnClickListener(view -> {
            stopService(new Intent(this, BeaconService.class));
            android.widget.Toast.makeText(this, "Bluetooth presence stopped", 0).show();
        });
        layout.addView(stop);
        setContentView(layout);
    }

    private void startPresence() {
        java.util.ArrayList<String> permissions = new java.util.ArrayList<>();
        for (String permission : new String[]{Manifest.permission.BLUETOOTH_ADVERTISE,
                Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.POST_NOTIFICATIONS}) {
            if (permission.equals(Manifest.permission.POST_NOTIFICATIONS) && android.os.Build.VERSION.SDK_INT < 33) continue;
            if (checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) permissions.add(permission);
        }
        if (permissions.isEmpty()) launch();
        else requestPermissions(permissions.toArray(new String[0]), 1);
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == 1) launch();
    }

    private void launch() {
        if (checkSelfPermission(Manifest.permission.BLUETOOTH_ADVERTISE) == PackageManager.PERMISSION_GRANTED
                && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED) {
            startForegroundService(new Intent(this, BeaconService.class));
            android.widget.Toast.makeText(this, "Check the Dynamic Lock notification for Bluetooth status", 0).show();
        } else {
            android.widget.Toast.makeText(this, "Allow Nearby devices to start Bluetooth presence", 1).show();
        }
    }
}
