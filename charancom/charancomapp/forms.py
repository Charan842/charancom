from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from .models import CustomUser, Email, Label

class CustomUserCreationForm(UserCreationForm):
    prefix = forms.CharField(
        max_length=150,
        help_text='Choose your unique email prefix (e.g., example for example@charan.uq)',
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    first_name = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    date_of_birth = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'})
    )
    profile_pic = forms.ImageField(required=False, widget=forms.FileInput(attrs={'class': 'form-control'}))
    password1 = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        help_text=UserCreationForm().fields['password1'].help_text,
    )
    password2 = forms.CharField(
        label='Password confirmation',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        strip=False,
        help_text=UserCreationForm().fields['password2'].help_text,
    )

    class Meta:
        model = CustomUser
        fields = ('prefix', 'first_name', 'last_name', 'date_of_birth', 'profile_pic', 'password1', 'password2')

    def clean_prefix(self):
        prefix = self.cleaned_data['prefix']
        email = f"{prefix}@charan.uq"
        if CustomUser.objects.filter(email=email).exists():
            raise forms.ValidationError('This email prefix is already taken.')
        return prefix

    def save(self, commit=True):
        user = super().save(commit=False)
        prefix = self.cleaned_data['prefix']
        user.email = f"{prefix}@charan.uq"
        user.username = user.email  # for compatibility
        if self.cleaned_data.get('profile_pic'):
            user.profile_pic = self.cleaned_data['profile_pic']
        if commit:
            user.save()
        return user

class CustomAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(attrs={'autofocus': True, 'class': 'form-control'})
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control'})
    )

class ComposeEmailForm(forms.Form):
    recipient = forms.ModelChoiceField(queryset=CustomUser.objects.all(), widget=forms.Select(attrs={'class': 'form-control'}))
    subject = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    body = forms.CharField(widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 8}))
    labels = forms.ModelMultipleChoiceField(
        queryset=Label.objects.none(),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select'}),
        label='Labels',
    )
    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields['labels'].queryset = Label.objects.filter(user=user)

class ProfileEditForm(forms.ModelForm):
    theme = forms.ChoiceField(
        choices=[('auto', 'Auto'), ('light', 'Light'), ('dark', 'Dark')],
        widget=forms.Select(attrs={'class': 'form-select'}),
        required=True,
        label='Theme',
    )
    profile_pic = forms.ImageField(required=False, widget=forms.FileInput(attrs={'class': 'form-control'}))
    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'date_of_birth', 'theme', 'profile_pic']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'date_of_birth': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }
    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get('profile_pic'):
            user.profile_pic = self.cleaned_data['profile_pic']
        if commit:
            user.save()
        return user

class LabelForm(forms.ModelForm):
    class Meta:
        model = Label
        fields = ['name', 'color']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'color': forms.TextInput(attrs={'type': 'color', 'class': 'form-control form-control-color', 'style': 'width: 3rem; padding: 0;'}),
        } 