from .models import Email, Notification

def unread_inbox_count(request):
    if request.user.is_authenticated:
        count = Email.objects.filter(recipient=request.user, status='inbox', is_read=False).count()
        notif_count = Notification.objects.filter(user=request.user, read=False).count()
    else:
        count = 0
        notif_count = 0
    return {
        'unread_inbox_count': count,
        'unread_notification_count': notif_count,
    } 