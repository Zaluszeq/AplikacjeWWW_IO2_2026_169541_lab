from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, generics
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Avg
from .models import Event, Category, Tag
from .serializers import EventModelSerializer, EventListSerializer
from django.contrib.auth.models import User
from rest_framework.permissions import AllowAny, IsAuthenticated
from .serializers import UserRegistrationSerializer, CurrentUserSerializer, ChangePasswordSerializer

# --- PODEJŚCIE 1: Klasa bazowa APIView ---
class EventListAPIView(APIView):
    """
    Ręczna obsługa metod GET i POST wewnątrz klasy APIView.
    """
    def get(self, request):
        events = Event.objects.filter(is_published=True).select_related('category', 'organizer').prefetch_related('tags')
        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = EventModelSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# --- PODEJŚCIE 2: Widoki generyczne (generics.*) ---
class EventListCreateGenericView(generics.ListCreateAPIView):
    """
    Automatycznie implementuje GET (lista) oraz POST (tworzenie).
    Metoda get_serializer_class pozwala użyć lżejszego serializatora dla GET!
    """
    queryset = Event.objects.select_related('category', 'organizer').prefetch_related('tags').all()

    def get_serializer_class(self):
        if self.request.method == 'GET':
            return EventListSerializer
        return EventModelSerializer


class EventRetrieveUpdateDestroyGenericView(generics.RetrieveUpdateDestroyAPIView):
    """
    Automatycznie implementuje GET (szczegóły), PUT, PATCH (edycja) oraz DELETE (usuwanie).
    """
    queryset = Event.objects.select_related('category', 'organizer').prefetch_related('tags').all()
    serializer_class = EventModelSerializer

class PlatformSummaryAPIView(APIView):
    def get(self, request):
        published = Event.objects.filter(is_published=True)
        now = timezone.now()

        average_ticket_price = published.aggregate(avg=Avg('price'))['avg']
        average_ticket_price = round(float(average_ticket_price or 0), 2)

        return Response({
            "total_published_events": published.count(),
            "upcoming_events_count": published.filter(date__gte=now).count(),
            "free_events_count": published.filter(price=0).count(),
            "categories_count": Category.objects.count(),
            "tags_count": Tag.objects.count(),
            "average_ticket_price": average_ticket_price,
        }, status=status.HTTP_200_OK)

class UserRegisterView(generics.CreateAPIView):
    """Publiczny endpoint rejestracji nowych użytkowników."""
    queryset = User.objects.all()
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]

class CurrentUserProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = CurrentUserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            request.user.set_password(serializer.validated_data['new_password'])
            request.user.save()
            return Response({"message": "Hasło zostało pomyślnie zmienione."}, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)