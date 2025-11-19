from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User

def auth_view(request):
    if request.user.is_authenticated:
        return redirect('/dashboard/')  # если уже вошёл

    if request.method == 'POST':
        action = request.POST.get('action')

        # === Регистрация ===
        if action == 'register':
            username = request.POST.get('username')
            email = request.POST.get('email')
            password = request.POST.get('password')

            if not username or not password:
                return render(request, 'accounts/auth.html', {'error': 'Заполните все поля'})

            if User.objects.filter(username=username).exists():
                return render(request, 'accounts/auth.html', {'error': 'Пользователь уже существует'})

            user = User.objects.create_user(username=username, email=email, password=password)
            login(request, user)
            return redirect('/dashboard/')

        # === Вход ===
        elif action == 'login':
            username = request.POST.get('username')
            password = request.POST.get('password')

            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                return redirect('/dashboard/')
            else:
                return render(request, 'accounts/auth.html', {'error': 'Неверный логин или пароль'})

    return render(request, 'accounts/auth.html')


def logout_view(request):
    logout(request)
    return redirect('/')
