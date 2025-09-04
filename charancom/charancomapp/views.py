from django.db import models
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.views import View
from django.contrib import messages
from .models import CustomUser, Email, Attachment, Label, ContactAdminRequest, Notification
from .forms import CustomUserCreationForm, CustomAuthenticationForm, ComposeEmailForm, ProfileEditForm, LabelForm
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.views.generic import TemplateView, ListView, CreateView, DetailView, UpdateView, DeleteView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy, reverse
from django.utils import timezone
from django.http import HttpResponseRedirect, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.db.models import Max, Count
import json
from django.core.mail import send_mail
import random
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required

# Create your views here.

class RegisterView(View):
    def get(self, request):
        form = CustomUserCreationForm()
        return render(request, 'register.html', {'form': form})

    def post(self, request):
        form = CustomUserCreationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            return redirect('inbox')
        return render(request, 'register.html', {'form': form})

class LoginView(View):
    def get(self, request):
        form = CustomAuthenticationForm()
        return render(request, 'login.html', {'form': form})

    def post(self, request):
        form = CustomAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            email = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(request, username=email, password=password)
            if user is not None:
                auth_login(request, user)
                return redirect('inbox')
            else:
                messages.error(request, 'Invalid email or password.')
        return render(request, 'login.html', {'form': form})

class LogoutView(View):
    def get(self, request):
        auth_logout(request)
        return redirect('login')

@method_decorator(login_required, name='dispatch')
class HomeView(TemplateView):
    template_name = 'home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            from .models import Email
            context['unread_inbox_count'] = Email.objects.filter(recipient=self.request.user, status='inbox', is_read=False).count()
        else:
            context['unread_inbox_count'] = 0
        return context

class InboxView(LoginRequiredMixin, ListView):
    model = Email
    template_name = 'inbox.html'
    context_object_name = 'sender_groups'

    def get_queryset(self):
        emails = Email.objects.filter(recipient=self.request.user, status='inbox')
        grouped = emails.values('sender').annotate(
            latest_id=Max('id'),
            count=Count('id')
        ).order_by('-latest_id')
        latest_emails = {g['sender']: Email.objects.get(id=g['latest_id']) for g in grouped}
        sender_groups = []
        for g in grouped:
            sender = CustomUser.objects.get(id=g['sender'])
            email = latest_emails[g['sender']]
            unread_count = emails.filter(sender=sender, is_read=False).count()
            sender_groups.append({
                'sender': sender,
                'latest_email': email,
                'count': g['count'],
                'unread_count': unread_count,
            })
        return sender_groups

class SentView(LoginRequiredMixin, ListView):
    model = Email
    template_name = 'sent.html'
    context_object_name = 'emails'
    def get_queryset(self):
        return Email.objects.filter(sender=self.request.user, status='sent').order_by('-sent_at')

class ArchiveView(LoginRequiredMixin, ListView):
    model = Email
    template_name = 'archive.html'
    context_object_name = 'emails'
    def get_queryset(self):
        return Email.objects.filter(recipient=self.request.user, status='archived').order_by('-archived_at')

class ComposeView(LoginRequiredMixin, View):
    template_name = 'compose.html'
    form_class = ComposeEmailForm
    success_url = reverse_lazy('sent')

    def get(self, request):
        form = self.form_class(user=request.user)
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        form = self.form_class(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            # Create sender's sent mail
            email = Email.objects.create(
                sender=request.user,
                recipient=form.cleaned_data['recipient'],
                subject=form.cleaned_data['subject'],
                body=form.cleaned_data['body'],
                status='sent',
            )
            email.labels.set(form.cleaned_data['labels'])
            files = request.FILES.getlist('attachments')
            for f in files:
                Attachment.objects.create(email=email, file=f)
            # Create recipient's inbox mail
            inbox_email = Email.objects.create(
                sender=request.user,
                recipient=form.cleaned_data['recipient'],
                subject=form.cleaned_data['subject'],
                body=form.cleaned_data['body'],
                status='inbox',
            )
            inbox_email.labels.set(form.cleaned_data['labels'])
            for f in files:
                Attachment.objects.create(email=inbox_email, file=f)
            return redirect(self.success_url)
        return render(request, self.template_name, {'form': form})

class EmailDetailView(LoginRequiredMixin, DetailView):
    model = Email
    template_name = 'email_detail.html'
    context_object_name = 'email'

    def get_queryset(self):
        # Only allow access to emails belonging to the user
        return Email.objects.filter(models.Q(recipient=self.request.user) | models.Q(sender=self.request.user))

    def get(self, request, *args, **kwargs):
        email = self.get_object()
        # Mark as read if in inbox and unread
        if email.recipient == request.user and not email.is_read:
            email.is_read = True
            email.save()
        return super().get(request, *args, **kwargs)

class ArchiveEmailView(LoginRequiredMixin, View):
    def post(self, request, pk):
        email = Email.objects.get(pk=pk, recipient=request.user)
        email.status = 'archived'
        email.archived_at = timezone.now()
        email.save()
        return HttpResponseRedirect(reverse('archive'))

class DeleteEmailView(LoginRequiredMixin, View):
    def post(self, request, pk):
        email = Email.objects.get(pk=pk)
        # Only allow delete if user is sender or recipient
        if email.recipient == request.user or email.sender == request.user:
            email.delete()
        return HttpResponseRedirect(reverse('inbox'))

class SearchView(LoginRequiredMixin, ListView):
    model = Email
    template_name = 'search_results.html'
    context_object_name = 'emails'

    def get_queryset(self):
        query = self.request.GET.get('q', '')
        sender = self.request.GET.get('sender', '')
        subject = self.request.GET.get('subject', '')
        date_from = self.request.GET.get('date_from', '')
        date_to = self.request.GET.get('date_to', '')
        label = self.request.GET.get('label', '')
        qs = Email.objects.filter((models.Q(recipient=self.request.user) | models.Q(sender=self.request.user)))
        if query:
            qs = qs.filter(
                models.Q(subject__icontains=query) |
                models.Q(sender__email__icontains=query) |
                models.Q(recipient__email__icontains=query)
            )
        if sender:
            qs = qs.filter(sender__email__icontains=sender)
        if subject:
            qs = qs.filter(subject__icontains=subject)
        if date_from:
            qs = qs.filter(sent_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(sent_at__date__lte=date_to)
        if label:
            qs = qs.filter(labels__id=label)
        return qs.order_by('-sent_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['query'] = self.request.GET.get('q', '')
        return context

class ProfileEditView(LoginRequiredMixin, UpdateView):
    model = CustomUser
    form_class = ProfileEditForm
    template_name = 'profile_edit.html'
    success_url = reverse_lazy('home')

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, 'Profile updated successfully!')
        return super().form_valid(form)


@require_POST
@csrf_exempt
@login_required
def profile_edit_ajax(request):
    user = request.user
    data = request.POST
    # Handle prefix change
    prefix = data.get('prefix')
    if prefix and prefix != user.prefix:
        if CustomUser.objects.filter(prefix=prefix).exclude(pk=user.pk).exists():
            return JsonResponse({'success': False, 'errors': {'prefix': ['This prefix is already taken.']}}, status=400)
        user.prefix = prefix
        user.email = f"{prefix}@charan.uq"
    # Handle notification preferences
    user.browser_notif = bool(data.get('browser_notif'))
    user.inapp_notif = bool(data.get('inapp_notif'))
    # Handle other profile fields (for edit profile modal)
    user.first_name = data.get('first_name', user.first_name)
    user.last_name = data.get('last_name', user.last_name)
    if data.get('date_of_birth'):
        user.date_of_birth = data.get('date_of_birth')
    if data.get('theme'):
        user.theme = data.get('theme')
    if 'profile_pic' in request.FILES:
        user.profile_pic = request.FILES['profile_pic']
    user.save()
    data = {
        'success': True,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'theme': user.theme,
        'profile_pic_url': user.profile_pic.url if user.profile_pic else '',
        'prefix': user.prefix,
        'browser_notif': user.browser_notif,
        'inapp_notif': user.inapp_notif,
    }
    return JsonResponse(data)


# New view for sender thread
class SenderThreadView(LoginRequiredMixin, ListView):
    model = Email
    template_name = 'sender_thread.html'
    context_object_name = 'emails'

    def get_queryset(self):
        sender_id = self.kwargs['sender_id']
        return Email.objects.filter(recipient=self.request.user, sender_id=sender_id, status='inbox').order_by('-sent_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['sender'] = CustomUser.objects.get(id=self.kwargs['sender_id'])
        return context

class StarredView(LoginRequiredMixin, ListView):
    model = Email
    template_name = 'starred.html'
    context_object_name = 'emails'
    def get_queryset(self):
        return Email.objects.filter((models.Q(recipient=self.request.user) | models.Q(sender=self.request.user)) & models.Q(starred=True)).order_by('-sent_at')

@require_POST
@login_required
def toggle_starred(request):
    email_id = request.POST.get('email_id')
    try:
        email = Email.objects.get(pk=email_id)
        if email.sender == request.user or email.recipient == request.user:
            email.starred = not email.starred
            email.save()
            return JsonResponse({'success': True, 'starred': email.starred})
        else:
            return JsonResponse({'success': False, 'error': 'Permission denied.'}, status=403)
    except Email.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Email not found.'}, status=404)

class LabelListView(LoginRequiredMixin, ListView):
    model = Label
    template_name = 'labels.html'
    context_object_name = 'labels'
    def get_queryset(self):
        return Label.objects.filter(user=self.request.user)

class LabelCreateView(LoginRequiredMixin, CreateView):
    model = Label
    form_class = LabelForm
    template_name = 'label_form.html'
    success_url = reverse_lazy('label_list')
    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

class LabelUpdateView(LoginRequiredMixin, UpdateView):
    model = Label
    form_class = LabelForm
    template_name = 'label_form.html'
    success_url = reverse_lazy('label_list')
    def get_queryset(self):
        return Label.objects.filter(user=self.request.user)

class LabelDeleteView(LoginRequiredMixin, DeleteView):
    model = Label
    template_name = 'label_confirm_delete.html'
    success_url = reverse_lazy('label_list')
    def get_queryset(self):
        return Label.objects.filter(user=self.request.user)

class LabelFilterView(LoginRequiredMixin, ListView):
    model = Email
    template_name = 'label_filter.html'
    context_object_name = 'emails'
    def get_queryset(self):
        label_id = self.kwargs['pk']
        return Email.objects.filter((models.Q(recipient=self.request.user) | models.Q(sender=self.request.user)) & models.Q(labels__id=label_id)).order_by('-sent_at')
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['label'] = Label.objects.get(pk=self.kwargs['pk'], user=self.request.user)
        return context

@require_POST
@login_required
def bulk_action(request):
    data = json.loads(request.body)
    action = data.get('action')
    ids = data.get('ids', [])
    user = request.user
    emails = Email.objects.filter(pk__in=ids).filter(models.Q(sender=user) | models.Q(recipient=user))
    if action == 'delete':
        emails.delete()
    elif action == 'archive':
        emails.update(status='archived', archived_at=timezone.now())
    elif action == 'unarchive':
        emails.filter(status='archived').update(status='inbox', archived_at=None)
    elif action == 'mark_read':
        emails.update(is_read=True)
    elif action == 'mark_unread':
        emails.update(is_read=False)
    else:
        return JsonResponse({'success': False, 'error': 'Invalid action.'}, status=400)
    return JsonResponse({'success': True})

@login_required
@require_GET
def api_new_emails(request):
    # Assume Email model has a 'notified' BooleanField (default False). If not, we can add it, or use another method.
    new_emails = Email.objects.filter(recipient=request.user, is_read=False, notified=False).order_by('-sent_at')
    count = new_emails.count()
    emails_data = [
        {
            'subject': email.subject,
            'sender': email.sender.email,
            'id': email.id,
        }
        for email in new_emails
    ]
    # Mark as notified
    new_emails.update(notified=True)
    return JsonResponse({'count': count, 'emails': emails_data})

@require_POST
@csrf_exempt
def contact_admin(request):
    email = request.POST.get('email', '')
    alt_contact = request.POST.get('alt_contact', '')
    message = request.POST.get('message', '')
    if not message:
        return JsonResponse({'success': False, 'error': 'Message is required.'}, status=400)
    req = ContactAdminRequest.objects.create(email=email, alt_contact=alt_contact, message=message)
    # Send email to admin
    send_mail(
        subject='[Charancom] New Contact Admin Request',
        message=f"From: {email or 'Unknown'}\nAlt Contact: {alt_contact}\n\nMessage:\n{message}",
        from_email=settings.DEFAULT_FROM_EMAIL if hasattr(settings, 'DEFAULT_FROM_EMAIL') else None,
        recipient_list=[a[1] for a in settings.ADMINS] if hasattr(settings, 'ADMINS') and settings.ADMINS else [settings.DEFAULT_FROM_EMAIL] if hasattr(settings, 'DEFAULT_FROM_EMAIL') else [],
        fail_silently=True,
    )
    return JsonResponse({'success': True})

@staff_member_required
def admin_requests(request):
    requests = ContactAdminRequest.objects.all().order_by('-created_at')
    
    # Calculate statistics
    total_requests = requests.count()
    pending_requests = requests.filter(handled=False).count()
    handled_requests = requests.filter(handled=True).count()
    completion_rate = (handled_requests / total_requests * 100) if total_requests > 0 else 0
    
    context = {
        'requests': requests,
        'total_requests': total_requests,
        'pending_requests': pending_requests,
        'handled_requests': handled_requests,
        'completion_rate': round(completion_rate, 1)
    }
    return render(request, 'admin_requests.html', context)

@require_POST
@csrf_exempt
@staff_member_required
def mark_request_handled(request):
    import json
    print("Received request body:", request.body)
    
    try:
        data = json.loads(request.body)
        print("Parsed data:", data)
        req_id = data.get('id')
        reply_message = data.get('reply_message', '')
        print(f"Request ID: {req_id}, Reply message: {reply_message}")
        
        if not req_id:
            return JsonResponse({'success': False, 'error': 'Request ID is required.'}, status=400)
        
        req = ContactAdminRequest.objects.get(id=req_id)
        print(f"Found request: {req}")
        req.handled = True
        req.save()
        print("Request marked as handled")
        
        # Send notification if possible
        if req.email and reply_message:
            try:
                user = CustomUser.objects.get(email=req.email)
                Notification.objects.create(user=user, message=reply_message)
                print(f"Notification created for user: {user.email}")
            except CustomUser.DoesNotExist:
                print(f"No user found with email: {req.email}")
                pass
        
        return JsonResponse({'success': True})
    except json.JSONDecodeError as e:
        print(f"JSON decode error: {e}")
        return JsonResponse({'success': False, 'error': 'Invalid JSON data.'}, status=400)
    except ContactAdminRequest.DoesNotExist:
        print(f"Request with ID {req_id} not found")
        return JsonResponse({'success': False, 'error': 'Request not found.'}, status=404)
    except Exception as e:
        print(f"Error in mark_request_handled: {e}")
        return JsonResponse({'success': False, 'error': str(e)}, status=500)

@require_POST
def notifications_mark_read(request):
    if request.user.is_authenticated:
        request.user.notifications.filter(read=False).update(read=True)
        return JsonResponse({'success': True})
    return JsonResponse({'success': False}, status=403)
