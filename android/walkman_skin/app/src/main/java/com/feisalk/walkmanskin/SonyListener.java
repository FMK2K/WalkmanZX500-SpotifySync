package com.feisalk.walkmanskin;

import android.service.notification.NotificationListenerService;

/**
 * Does nothing itself. Its only job is to exist and be enabled in
 * Settings -> Notification access, which is what lets this app call
 * MediaSessionManager.getActiveSessions(...) without system privilege.
 */
public class SonyListener extends NotificationListenerService {
}
