from django.shortcuts import render, redirect, get_object_or_404
from django.db import transaction
from django.contrib.auth.models import User
from .models import Patient, Referral, Insurance, Provider, Location, AppointmentInfo, Cost
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import authenticate, logout
from django.core.exceptions import PermissionDenied

@login_required
def home(request): 
    return render(request, "core/home.html") 

@login_required
def portal(request):
    error = None

    try:
        patient = request.user.patient
    except Patient.DoesNotExist:
        error = "Your account is not linked to a patient profile."
        return render(request, "core/portal.html", {
            "error": error,
            "referrals": Referral.objects.none(),
        })

    referrals = Referral.objects.filter(
        patient=patient
    ).order_by("-referral_date")

    if request.method == "POST":
        referral_id = request.POST.get("referral_id")

        try:
            referral = referrals.get(id=referral_id)
            return redirect("view_referral", referral_id=referral.id)
        except (Referral.DoesNotExist, ValueError, TypeError):
            error = "Please select a valid referral."

    return render(request, "core/portal.html", {
        "error": error,
        "referrals": referrals,
    })
    
@login_required
def my_referrals(request):
    try:
        patient = request.user.patient
    except Patient.DoesNotExist:
        return render(request, "core/my_referrals.html", {
            "error": "Your account is not linked to a patient profile.",
            "referrals": Referral.objects.none(),
        })

    referrals = Referral.objects.filter(
        patient=patient
    ).order_by("-referral_date")

    return render(request, "core/my_referrals.html", {
        "referrals": referrals,
    })

@login_required
def listings(request):
    specialty = request.GET.get("specialty", "")
    location = request.GET.get("location", "")
    insurance = request.GET.get("insurance", "")
    experience = request.GET.get("experience", "")
    language = request.GET.get("language", "").strip()

    specialists = Provider.objects.all()

    if specialty:
        specialists = specialists.filter(specialty=specialty)

    if location.isdigit():
        specialists = specialists.filter(location_id=location)

    if insurance.isdigit():
        specialists = specialists.filter(accepted_insurance__id=insurance)

    if experience.isdigit():
        specialists = specialists.filter(years_of_practice__gte=int(experience))

    if language:
        specialists = specialists.filter(spoken_languages__icontains=language)

    specialists = specialists.distinct().order_by("last_name", "first_name")

    try:
        patient = request.user.patient
    except Patient.DoesNotExist:
        patient = None

    for specialist in specialists:
        appointment = AppointmentInfo.objects.filter(provider=specialist).first()
        specialist.display_wait_time = (
            appointment.wait_time
            if appointment
            else "Not specified"
        )

        if patient and patient.insurance:
            specialist.is_in_network = (
                specialist.accepted_insurance.filter(
                    id=patient.insurance.id
                ).exists()
            )
            if specialist.is_in_network:
                cost = Cost.objects.filter(
                    insurance_id=patient.insurance_id
                ).first()

                specialist.display_cost = (
                    cost.expected_cost
                    if cost and cost.expected_cost
                    else "Not specified"
                )
            else:
                specialist.display_cost = max(
                    Cost.COST_TYPES,
                    key=lambda choice: int(
                        choice[0].replace("$", "")
                    )
                )[0]
                                                                                  
        else:
            specialist.is_in_network = False
            specialist.display_cost = "Not specified"

        specialist.network_status = (
            "In-house"
            if specialist.is_in_network
            else "Out-of-house"
        )

    return render(request, "core/listings.html", {
        "specialists": specialists,
        "specialties": Provider._meta.get_field("specialty").choices,
        "locations": Location.objects.all(),
        "insurances": Insurance.objects.all(),
        "selected_specialty": specialty,
        "selected_location": location,
        "selected_insurance": insurance,
        "selected_experience": experience,
        "selected_language": language
    })

@login_required
def appointments(request): 
    return render(request, "core/placeholder.html", {"role": "Appointments"})



def create_account(request):
    insurance_options = Insurance.objects.all()

    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        date_of_birth = request.POST.get("date_of_birth")
        phone_number = request.POST.get("phone_number", "").strip()
        email = request.POST.get("email", "").strip()
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password")
        confirm_password = request.POST.get("confirm_password")
        insurance_name = request.POST.get("insurance")

        if password != confirm_password:
            return render(request, "core/create_account.html", {
                "error": "Passwords do not match.",
                "insurance_options": insurance_options,
            })

        if User.objects.filter(username=username).exists():
            return render(request, "core/create_account.html", {
                "error": "Username already exists.",
                "insurance_options": insurance_options,
            })

        try:
            insurance = Insurance.objects.get(name=insurance_name)
        except Insurance.DoesNotExist:
            return render(request, "core/create_account.html", {
                "error": "Please select a valid insurance option.",
                "insurance_options": insurance_options,
            })

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name,
                )

                Patient.objects.create(
                    user=user,
                    first_name=first_name,
                    last_name=last_name,
                    date_of_birth=date_of_birth,
                    phone_number=phone_number,
                    insurance=insurance,
                )
        except Exception:
            return render(request, "core/create_account.html", {
                "error": "We couldn't create your account. Please check your information and try again.",
                "insurance_options": insurance_options,
            })

        return redirect("login")

    return render(request, "core/create_account.html", {
        "insurance_options": insurance_options,
    })

# Show one referral. Only the owning patient or staff can view it (HR-67).
@login_required
def view_referral(request, referral_id):
    referral = get_object_or_404(Referral, id=referral_id)

    owns_referral = (
        hasattr(request.user, "patient")
        and referral.patient == request.user.patient
    )
    if not (owns_referral or request.user.is_staff):
        raise PermissionDenied

    return render(request, "core/view_referral.html", {"referral": referral})

def login_page(request):
    error = None
    if request.method == "POST":
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect('home')
        else:
            error = "Invalid username or password."

    return render(request, "core/Login.html", {"error": error})

def logout_view(request):
    logout(request)
    return redirect('login')

@login_required
def edit_account(request):
    admin_error = None
    error = None
    delete_success = None
    
    if request.user.is_staff:
        admin_error = "Admins utlize the admin portal to modify admin accounts."
        return render(request, "core/portal.html", {"admin_error": admin_error})
    
    if request.method == "POST":
        user = request.user

        username = request.POST.get("username","").strip()
        email = request.POST.get("email","").strip()
        current_password = request.POST.get("current_password","")
        password = request.POST.get("password","")
        verify_password = request.POST.get("verify_password","")
        confirmation = request.POST.get("confirmation", "").strip()

        if not user.check_password(current_password):
            return render(request, "core/edit_account.html", {"error": "Current password is incorrect."})
        
        # User account deletion: With password confirmation and error handling. User must type 'DELETE' to confirm.
        if "delete_account" in request.POST:
            if confirmation == "DELETE":
                user.delete()
                logout(request)
                delete_success = "Your account has been deleted."
                return render(request, "core/Login.html", {"delete_success": delete_success})
            else:
                error = 'You must type "DELETE" to confirm.'
                return render(request, "core/edit_account.html", {"error": error})

        if username:
            if User.objects.filter(username=username).exclude(id=user.id).exists():
                error = "Username already exists."
                return render(request, "core/edit_account.html", {"error": error})

            user.username = username

        if email:
            user.email = email
            
        if password:
            if password != verify_password:
                return render(request, "core/edit_account.html", {"error": "Passwords do not match."})
            user.set_password(password)

        user.save()
        update_session_auth_hash(request, user)
        return redirect("home")
    
    return render(request, "core/edit_account.html", {"error": error})
