from django.core.paginator import Paginator
from django.db.models import Max, Q, Value
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import render
from apps.ads.models import Ad
from apps.accounts.models import CustomUser, FavoriteAd, Profile


def health(request):
    return JsonResponse({'status': 'ok'})

def home(request):
    view_mode = request.GET.get('view', 'ads')
    if view_mode not in {'ads', 'profiles'}:
        view_mode = 'ads'

    query = request.GET.get('q', '').strip()[:100]
    selected_zone = request.GET.get('zone', '').strip()
    valid_zones = {value for value, _label in Profile.MUNICIPIOS}

    ads = (
        Ad.objects
        .filter(status=Ad.Status.ACTIVE, trashed_at__isnull=True, owner__trashed_at__isnull=True)
        .select_related('owner__profile', 'promotion_product')
        .prefetch_related('gallery', 'services')
    )

    if query:
        ads = ads.filter(
            Q(title__icontains=query)
            | Q(public_description__icontains=query)
            | Q(services__name__icontains=query)
            | Q(owner__username__icontains=query)
        )

    if selected_zone in valid_zones:
        ads = ads.filter(owner__profile__zone=selected_zone)
    else:
        selected_zone = ''

    ads = (
        ads
        .annotate(_promo_priority=Coalesce('promotion_product__priority_weight', 0))
        .distinct()
        .order_by('-_promo_priority', '-created_at')
    )
    ads_total = ads.count()

    profiles = (
        CustomUser.objects
        .filter(
            type=CustomUser.Types.PROFESSIONAL,
            is_active=True,
            trashed_at__isnull=True,
            profile__isnull=False,
        )
        .select_related('profile')
    )

    if query:
        profiles = profiles.filter(
            Q(username__icontains=query)
            | Q(profile__bio__icontains=query)
        )

    if selected_zone:
        profiles = profiles.filter(profile__zone=selected_zone)

    profiles = (
        profiles
        .annotate(
            _promo_priority=Coalesce(
                Max(
                    'ads__promotion_product__priority_weight',
                    filter=Q(ads__status=Ad.Status.ACTIVE, ads__trashed_at__isnull=True),
                ),
                Value(0),
            )
        )
        .distinct()
        .order_by('-_promo_priority', 'username')
    )
    profiles_total = profiles.count()

    favorite_ids = set()
    if request.user.is_authenticated and request.user.type == CustomUser.Types.CLIENT:
        favorite_ids = set(FavoriteAd.objects.filter(user=request.user).values_list('ad_id', flat=True))

    active_qs = ads if view_mode == 'ads' else profiles
    page_obj = Paginator(active_qs, 12).get_page(request.GET.get('page'))

    return render(request, 'home.html', {
        'services': ads,
        'professionals': profiles,
        'page_obj': page_obj,
        'view_mode': view_mode,
        'ads_total': ads_total,
        'profiles_total': profiles_total,
        'favorite_ids': favorite_ids,
        'zones': Profile.MUNICIPIOS,
        'query': query,
        'selected_zone': selected_zone,
        'filters_active': bool(query or selected_zone),
    })
