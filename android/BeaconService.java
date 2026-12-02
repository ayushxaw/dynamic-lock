package org.dynamiclock.companion;

import android.app.*;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.*;
import android.content.Intent;
import android.os.*;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

public final class BeaconService extends Service {
    private static final String CHANNEL = "presence";
    private static final ParcelUuid UUID = ParcelUuid.fromString("b27c93ba-f166-4761-8a21-67bdf5353761");
    private final Handler handler = new Handler(Looper.getMainLooper());
    private BluetoothLeAdvertiser advertiser;
    private AdvertisingSetCallback callback;
    private AdvertisingSet active;
    private long slot = Long.MIN_VALUE;
    private long retryAt;
    private long callbackDeadline;
    private String status;
    static volatile String currentStatus = "Bluetooth presence is off";
    private Mac mac;
    private PowerManager.WakeLock wake;

    private Notification notification(String message) {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL).setContentTitle("Dynamic Lock")
                .setSmallIcon(R.drawable.ic_presence)
                .setContentText(message).setContentIntent(open).setOngoing(true).build();
    }

    private void status(String message) {
        if (!message.equals(status)) {
            status = message;
            currentStatus = message;
            getSystemService(NotificationManager.class).notify(1, notification(message));
        }
    }

    @Override public void onCreate() {
        super.onCreate();
        getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel(CHANNEL, "Bluetooth presence", NotificationManager.IMPORTANCE_LOW));
        startForeground(1, notification("Starting Bluetooth presence"));
        currentStatus = "Starting Bluetooth presence";
        wake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "DynamicLock:Beacon");
        String key = getSharedPreferences("private", MODE_PRIVATE).getString("key", "");
        if (key.length() != 32) { stopSelf(); return; }
        byte[] bytes = new byte[16];
        for (int i = 0; i < bytes.length; i++) bytes[i] = (byte) Integer.parseInt(key.substring(i * 2, i * 2 + 2), 16);
        try {
            mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(bytes, "HmacSHA256"));
        } catch (GeneralSecurityException failure) {
            stopSelf();
            return;
        }
        handler.post(tick);
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) { return START_NOT_STICKY; }
    @Override public IBinder onBind(Intent intent) { return null; }

    private AdvertiseData data(long currentSlot) {
        byte[] digest = mac.doFinal(("DynamicLock/1:" + currentSlot).getBytes(StandardCharsets.US_ASCII));
        return new AdvertiseData.Builder().addServiceData(UUID, Arrays.copyOf(digest, 8)).build();
    }

    private void clear() {
        AdvertisingSetCallback old = callback;
        callback = null;
        active = null;
        if (wake.isHeld()) wake.release();
        if (advertiser != null && old != null) {
            try { advertiser.stopAdvertisingSet(old); } catch (IllegalStateException | SecurityException ignored) {}
        }
        advertiser = null;
    }

    private void failed() {
        clear();
        retryAt = SystemClock.elapsedRealtime() + 5000;
        status("Bluetooth could not broadcast. Retrying.");
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            try { updateBeacon(); }
            catch (SecurityException revoked) {
                status("Allow Nearby devices in Android Settings.");
                clear();
            } catch (IllegalStateException | IllegalArgumentException bluetoothFailure) {
                failed();
            }
            handler.postDelayed(this, 2000);
        }
    };

    private void updateBeacon() {
        BluetoothAdapter adapter = getSystemService(BluetoothManager.class).getAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            clear();
            status("Waiting for Bluetooth to be turned on");
            return;
        }
        if (SystemClock.elapsedRealtime() < retryAt) return;
        if (callback != null && active == null && SystemClock.elapsedRealtime() >= callbackDeadline) {
            failed();
            return;
        }
        long currentSlot = System.currentTimeMillis() / 5000;
        if (active != null && currentSlot != slot) {
            active.setAdvertisingData(data(currentSlot));
            slot = currentSlot;
        }
        if (callback != null) return;
        advertiser = adapter.getBluetoothLeAdvertiser();
        if (advertiser == null) { failed(); return; }
        // Refresh the rotating token even when the screen is off.
        wake.acquire();
        callback = new AdvertisingSetCallback() {
            @Override public void onAdvertisingSetStarted(AdvertisingSet set, int power, int result) {
                if (callback != this) return;
                if (result != ADVERTISE_SUCCESS || set == null) { failed(); return; }
                active = set;
                status("Broadcasting Bluetooth presence");
            }

            @Override public void onAdvertisingDataSet(AdvertisingSet set, int result) {
                if (callback == this && result != ADVERTISE_SUCCESS) failed();
            }

            @Override public void onAdvertisingSetStopped(AdvertisingSet set) {
                if (callback == this) failed();
            }
        };
        slot = currentSlot;
        callbackDeadline = SystemClock.elapsedRealtime() + 8000;
        AdvertisingSetParameters params = new AdvertisingSetParameters.Builder()
                .setLegacyMode(true).setConnectable(false).setScannable(false)
                .setInterval(AdvertisingSetParameters.INTERVAL_MEDIUM)
                .setTxPowerLevel(AdvertisingSetParameters.TX_POWER_MEDIUM).build();
        advertiser.startAdvertisingSet(params, data(slot), null, null, null, 0, 0, callback, handler);
    }

    @Override public void onDestroy() {
        handler.removeCallbacks(tick);
        clear();
        currentStatus = "Bluetooth presence is off";
        super.onDestroy();
    }
}
