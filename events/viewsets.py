from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticatedOrReadOnly, IsAuthenticated
from datetime import timedelta
from django.utils import timezone
from django.shortcuts import get_object_or_404
from .models import Category, Event, Tag, Ticket
from .serializers import (
    CategorySerializer, TagSerializer,
    EventModelSerializer, EventListSerializer, TicketSerializer
)

class CategoryViewSet(viewsets.ModelViewSet):
    """
    Kompletny zestaw operacji CRUD dla kategorii wydarzeń.
    """
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    def destroy(self, request, *args, **kwargs):
        """Blokada usunięcia kategorii, która posiada przypisane wydarzenia."""
        category = self.get_object()
        if category.events.exists():
            return Response(
                {"error": "Nie można usunąć kategorii, do której są przypisane wydarzenia."},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().destroy(request, *args, **kwargs)

    # Niestandardowa akcja dla konkretnej kategorii: GET /events/api/v1/categories/{id}/events/
    @action(detail=True, methods=['get'])
    def events(self, request, pk=None):
        """Zwraca opublikowane wydarzenia przypisane do danej kategorii."""
        category = self.get_object()
        events = category.events.filter(is_published=True).select_related('category', 'organizer').prefetch_related('tags')
        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer

    @action(detail=True, methods=['get'])
    def events(self, request, pk=None):
        tag = self.get_object()
        events = tag.events.filter(is_published=True).select_related('category', 'organizer').prefetch_related('tags')
        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

class EventViewSet(viewsets.ModelViewSet):
    """
    Kompletny zestaw operacji CRUD dla wydarzeń z dynamicznym wyborem serializatora
    oraz niestandardowymi akcjami biznesowymi.
    """
    queryset = Event.objects.select_related('category', 'organizer').prefetch_related('tags').all()
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_serializer_class(self):
        """
        Dla listy wydarzeń oraz akcji zwracających kolekcje używamy lżejszego EventListSerializer.
        Dla szczegółów (retrieve) oraz zapisu (create, update, partial_update) używamy EventModelSerializer.
        """
        if self.action in ['list', 'upcoming', 'free_events']:
            return EventListSerializer
        return EventModelSerializer

    def perform_create(self, serializer):
        """Automatyczne powiązanie tworzonego wydarzenia z zalogowanym użytkownikiem."""
        serializer.save(organizer=self.request.user)

    # Niestandardowa akcja dla kolekcji: GET /events/api/v1/events/upcoming/
    @action(detail=False, methods=['get'])
    def upcoming(self, request):
        """Zwraca wyłącznie opublikowane wydarzenia, które odbędą się w przyszłości."""
        upcoming_events = self.get_queryset().filter(
            is_published=True,
            date__gte=timezone.now()
        ).order_by('date')
        serializer = self.get_serializer(upcoming_events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    # Niestandardowa akcja dla pojedynczego obiektu: POST /events/api/v1/events/{id}/publish_toggle/
    @action(detail=True, methods=['post'])
    def publish_toggle(self, request, pk=None):
        """Przełącza status publikacji wydarzenia (is_published)."""
        event = self.get_object()
        event.is_published = not event.is_published
        event.save(update_fields=['is_published', 'updated_at'])
        status_text = "opublikowane" if event.is_published else "ukryte"
        return Response({
            "message": f"Wydarzenie '{event.title}' zostało {status_text}.",
            "is_published": event.is_published
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post', 'delete'], url_path='manage-tags')
    def manage_tags(self, request, pk=None):
        event = self.get_object()

        if 'tag_id' not in request.data:
            return Response({"error": "Pole 'tag_id' jest wymagane."}, status=status.HTTP_400_BAD_REQUEST)

        tag = get_object_or_404(Tag, pk=request.data['tag_id'])

        if request.method == 'POST':
            event.tags.add(tag)
        elif request.method == 'DELETE':
            event.tags.remove(tag)

        return Response(TagSerializer(event.tags.all(), many=True).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'])
    def free_events(self, request):
        free = self.get_queryset().filter(is_published=True, price=0)
        serializer = self.get_serializer(free, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], permission_classes=[IsAuthenticated])
    def my_organized(self, request):
        events = self.get_queryset().filter(organizer=request.user).order_by('-date')

        if request.query_params.get('is_published', '').lower() == 'false':
            events = events.filter(is_published=False)

        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def duplicate(self, request, pk=None):
        original = self.get_object()
        new_event = Event.objects.create(
            title=f"{original.title} (Kopia)",
            slug=f"{original.slug}-kopia-{int(timezone.now().timestamp())}",
            category=original.category,
            organizer=request.user,
            description=original.description,
            location=original.location,
            date=original.date + timedelta(days=7),
            capacity=original.capacity,
            price=original.price,
            is_published=False,
        )
        new_event.tags.set(original.tags.all())
        serializer = EventModelSerializer(new_event)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

class TicketViewSet(viewsets.ModelViewSet):
    """
    Endpoint biletów bieżącego użytkownika.
    """
    serializer_class = TicketSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Ticket.objects.filter(
            user=self.request.user
        ).select_related('event', 'user')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
