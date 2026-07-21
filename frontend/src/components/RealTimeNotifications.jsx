import React from 'react';
import { useNotification } from './NotificationSystem';

const RealTimeNotifications = () => {
    const { notifications } = useNotification();

    if (notifications.length === 0) return null;

    return (
        <div className="notifications-container">
            {notifications.map(notification => (
                <div key={notification.id} className={`notification ${notification.type}`}>
                    {notification.message}
                </div>
            ))}
        </div>
    );
};

export default RealTimeNotifications;
