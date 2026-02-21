from django.urls import path
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login
import json
from datetime import datetime, timedelta
from django.db.models import Count, Sum, Q
from django.views.decorators.http import require_http_methods
from django.core.serializers import serialize
from django.utils import timezone
import json
from hospital.models import Patient, Doctor, Appointment, Billing, Pharmacy

def home(request):
    return JsonResponse({"status": "HMS API Running", "modules": ["patients", "doctors", "appointments", "billing", "pharmacy"]})

@csrf_exempt
@require_http_methods(["POST"])
def login_view(request):
    try:
        data = json.loads(request.body)
        username = data.get('username')
        password = data.get('password')
        
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return JsonResponse({"success": True, "message": "Login successful"})
        else:
            return JsonResponse({"success": False, "message": "Invalid credentials"}, status=401)
    except Exception as e:
        return JsonResponse({"success": False, "message": str(e)}, status=400)

@csrf_exempt
def logout_view(request):
    from django.contrib.auth import logout as django_logout
    from hospital.models import ActivityLog
    from django.utils import timezone
    
    # Log logout activity
    if request.user.is_authenticated:
        ActivityLog.objects.create(
            user=request.user,
            action='LOGOUT',
            model_name='User',
            description=f'User {request.user.username} logged out',
            ip_address=get_client_ip(request)
        )
    
    django_logout(request)
    return JsonResponse({"success": True, "message": "Logout successful"})

@csrf_exempt
def generate_otp(request):
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed"}, status=405)
    
    try:
        data = json.loads(request.body)
        username = data.get('username')
        
        if not username:
            return JsonResponse({"error": "Username required"}, status=400)
        
        from django.contrib.auth.models import User
        from hospital.models import OTPVerification
        import random
        from django.utils import timezone
        from datetime import timedelta
        
        user = User.objects.get(username=username)
        
        # Generate 6-digit OTP
        otp_code = f"{random.randint(100000, 999999)}"
        
        # Create OTP record
        otp = OTPVerification.objects.create(
            user=user,
            otp_code=otp_code,
            expires_at=timezone.now() + timedelta(minutes=5)
        )
        
        # Log OTP generation
        from hospital.models import ActivityLog
        ActivityLog.objects.create(
            user=user,
            action='CREATE',
            model_name='OTP',
            description=f'OTP generated for user {username}',
            ip_address=get_client_ip(request)
        )
        
        return JsonResponse({
            "success": True,
            "message": "OTP sent successfully",
            "otp_code": otp_code  # In production, send via SMS/email
        })
        
    except User.DoesNotExist:
        return JsonResponse({"error": "User not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@csrf_exempt
def verify_otp(request):
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed"}, status=405)
    
    try:
        data = json.loads(request.body)
        username = data.get('username')
        otp_code = data.get('otp')
        
        if not username or not otp_code:
            return JsonResponse({"error": "Username and OTP required"}, status=400)
        
        from django.contrib.auth.models import User
        from hospital.models import OTPVerification, ActivityLog
        from django.utils import timezone
        
        user = User.objects.get(username=username)
        
        # Verify OTP
        otp = OTPVerification.objects.filter(
            user=user,
            otp_code=otp_code,
            is_verified=False,
            expires_at__gt=timezone.now()
        ).first()
        
        if not otp:
            return JsonResponse({"error": "Invalid or expired OTP"}, status=400)
        
        # Mark OTP as verified
        otp.is_verified = True
        otp.save()
        
        # Log OTP verification
        ActivityLog.objects.create(
            user=user,
            action='UPDATE',
            model_name='OTP',
            description=f'OTP verified for user {username}',
            ip_address=get_client_ip(request)
        )
        
        return JsonResponse({
            "success": True,
            "message": "OTP verified successfully"
        })
        
    except User.DoesNotExist:
        return JsonResponse({"error": "User not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

def get_documents(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    try:
        from hospital.models import UserRole, Document
        user_role = UserRole.objects.get(user=request.user).role
    except UserRole.DoesNotExist:
        user_role = 'PATIENT'
    
    # Get patient ID from query parameter
    patient_id = request.GET.get('patient_id')
    
    # Filter documents based on user role
    if user_role == 'PATIENT':
        # Patients can only see their own documents
        try:
            patient = Patient.objects.get(name__icontains=request.user.username)
            documents = Document.objects.filter(patient=patient)
        except Patient.DoesNotExist:
            return JsonResponse({"error": "Patient not found"}, status=404)
    elif user_role in ['DOCTOR', 'NURSE', 'RECEPTIONIST', 'PHARMACIST']:
        # Medical staff can see documents if patient_id is provided
        if patient_id:
            documents = Document.objects.filter(patient_id=patient_id)
        else:
            documents = Document.objects.all()
    elif user_role == 'ADMIN':
        # Admin can see all documents
        documents = Document.objects.all()
    else:
        return JsonResponse({"error": "Access denied"}, status=403)
    
    document_data = []
    for doc in documents:
        document_data.append({
            'id': doc.id,
            'title': doc.title,
            'document_type': doc.document_type,
            'description': doc.description,
            'upload_date': doc.upload_date.strftime("%Y-%m-%d %H:%M"),
            'uploaded_by': doc.uploaded_by.username if doc.uploaded_by else 'System',
            'is_confidential': doc.is_confidential,
            'file_name': doc.file.name.split('/')[-1] if doc.file else None,
            'file_size': doc.file.size if doc.file else 0,
            'patient_name': doc.patient.name
        })
    
    return JsonResponse(document_data, safe=False)

@csrf_exempt
def upload_document(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed"}, status=405)
    
    try:
        from hospital.models import UserRole, Document
        user_role = UserRole.objects.get(user=request.user).role
    except UserRole.DoesNotExist:
        user_role = 'PATIENT'
    
    # Check permissions
    if user_role not in ['ADMIN', 'DOCTOR', 'NURSE', 'RECEPTIONIST']:
        return JsonResponse({"error": "Access denied. Only medical staff can upload documents."}, status=403)
    
    try:
        # Get form data
        title = request.POST.get('title')
        document_type = request.POST.get('document_type')
        patient_name = request.POST.get('patient_name')
        description = request.POST.get('description', '')
        is_confidential = request.POST.get('is_confidential', 'false').lower() == 'true'
        
        # Get uploaded file
        uploaded_file = request.FILES.get('file')
        
        if not uploaded_file:
            return JsonResponse({"error": "No file uploaded"}, status=400)
        
        # Validate file type
        allowed_extensions = ['.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png', '.txt']
        file_extension = uploaded_file.name.lower().split('.')[-1]
        if f'.{file_extension}' not in allowed_extensions:
            return JsonResponse({"error": f"File type .{file_extension} not allowed"}, status=400)
        
        # Get or create patient by name
        try:
            patient = Patient.objects.get(name__iexact=patient_name)
        except Patient.DoesNotExist:
            # Create new patient if not exists
            patient = Patient.objects.create(
                name=patient_name,
                age=30,
                gender='Other',
                phone='0000000000',
                email=f'{patient_name.lower().replace(" ", ".")}@hospital.com',
                address='Address to be updated',
                diagnosis='Document upload'
            )
        
        # Create document
        document = Document.objects.create(
            patient=patient,
            title=title,
            document_type=document_type,
            file=uploaded_file,
            description=description,
            uploaded_by=request.user,
            is_confidential=is_confidential
        )
        
        # Log activity
        from hospital.models import ActivityLog
        ActivityLog.objects.create(
            user=request.user,
            action='CREATE',
            model_name='Document',
            object_id=document.id,
            description=f'Uploaded document: {title} for {patient.name}',
            ip_address=get_client_ip(request)
        )
        
        return JsonResponse({
            "success": True,
            "message": "Document uploaded successfully",
            "document_id": document.id
        })
        
    except Patient.DoesNotExist:
        return JsonResponse({"error": "Patient not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

def download_document(request, document_id):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    try:
        from hospital.models import UserRole, Document
        user_role = UserRole.objects.get(user=request.user).role
    except UserRole.DoesNotExist:
        user_role = 'PATIENT'
    
    try:
        document = Document.objects.get(id=document_id)
        
        # Check permissions
        if user_role == 'PATIENT':
            # Patients can only download their own documents
            try:
                patient = Patient.objects.get(name__icontains=request.user.username)
                if document.patient != patient:
                    return JsonResponse({"error": "Access denied"}, status=403)
            except Patient.DoesNotExist:
                return JsonResponse({"error": "Patient not found"}, status=404)
        elif user_role not in ['ADMIN', 'DOCTOR', 'NURSE', 'RECEPTIONIST', 'PHARMACIST']:
            return JsonResponse({"error": "Access denied"}, status=403)
        
        # Serve file
        from django.http import FileResponse
        import os
        
        if document.file and os.path.exists(document.file.path):
            response = FileResponse(document.file, as_attachment=True, filename=document.file.name.split('/')[-1])
            return response
        else:
            return JsonResponse({"error": "File not found"}, status=404)
            
    except Document.DoesNotExist:
        return JsonResponse({"error": "Document not found"}, status=404)

@csrf_exempt
def delete_document(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed"}, status=405)
    
    try:
        from hospital.models import UserRole, Document
        user_role = UserRole.objects.get(user=request.user).role
    except UserRole.DoesNotExist:
        user_role = 'PATIENT'
    
    # Check permissions
    if user_role not in ['ADMIN', 'DOCTOR']:
        return JsonResponse({"error": "Access denied. Only doctors and admins can delete documents."}, status=403)
    
    try:
        data = json.loads(request.body)
        document_id = data.get('document_id')
        
        document = Document.objects.get(id=document_id)
        patient_name = document.patient.name
        document_title = document.title
        
        # Delete file
        if document.file:
            document.file.delete()
        
        # Delete document record
        document.delete()
        
        # Log activity
        from hospital.models import ActivityLog
        ActivityLog.objects.create(
            user=request.user,
            action='DELETE',
            model_name='Document',
            object_id=document_id,
            description=f'Deleted document: {document_title} for {patient_name}',
            ip_address=get_client_ip(request)
        )
        
        return JsonResponse({
            "success": True,
            "message": "Document deleted successfully"
        })
        
    except Document.DoesNotExist:
        return JsonResponse({"error": "Document not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

def get_document_archives(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    try:
        from hospital.models import UserRole, DocumentArchive
        user_role = UserRole.objects.get(user=request.user).role
    except UserRole.DoesNotExist:
        user_role = 'PATIENT'
    
    # Get patient ID from query parameter
    patient_id = request.GET.get('patient_id')
    
    # Filter archives based on user role
    if user_role == 'PATIENT':
        # Patients can only see their own archives
        try:
            patient = Patient.objects.get(name__icontains=request.user.username)
            archives = DocumentArchive.objects.filter(patient=patient, is_active=True)
        except Patient.DoesNotExist:
            return JsonResponse({"error": "Patient not found"}, status=404)
    elif user_role in ['ADMIN', 'DOCTOR', 'NURSE', 'RECEPTIONIST', 'PHARMACIST']:
        # Medical staff can see archives if patient_id is provided
        if patient_id:
            archives = DocumentArchive.objects.filter(patient_id=patient_id, is_active=True)
        else:
            archives = DocumentArchive.objects.filter(is_active=True)
    else:
        return JsonResponse({"error": "Access denied"}, status=403)
    
    archive_data = []
    for archive in archives:
        archive_data.append({
            'id': archive.id,
            'archive_name': archive.archive_name,
            'description': archive.description,
            'created_date': archive.created_date.strftime("%Y-%m-%d %H:%M"),
            'created_by': archive.created_by.username if archive.created_by else 'System',
            'document_count': 0,  # Simplified for now
            'patient_name': archive.patient.name
        })
    
    return JsonResponse(archive_data, safe=False)

@csrf_exempt
def create_document_archive(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed"}, status=405)
    
    try:
        from hospital.models import UserRole, DocumentArchive
        user_role_obj = UserRole.objects.get(user=request.user)
        user_role = user_role_obj.role
    except UserRole.DoesNotExist:
        return JsonResponse({"error": f"User role not found for user {request.user.username}"}, status=403)
    
    # Check permissions
    if user_role not in ['ADMIN', 'DOCTOR', 'NURSE']:
        return JsonResponse({"error": f"Access denied. User role {user_role} not authorized to create archives."}, status=403)
    
    try:
        data = json.loads(request.body)
        patient_name = data['patient_name']
        archive_name = data['archive_name']
        description = data.get('description', '')
        
        # Get or create patient by name
        try:
            patient = Patient.objects.get(name__iexact=patient_name)
        except Patient.DoesNotExist:
            # Create new patient if not exists
            patient = Patient.objects.create(
                name=patient_name,
                age=30,
                gender='Other',
                phone='0000000000',
                email=f'{patient_name.lower().replace(" ", ".")}@hospital.com',
                address='Address to be updated',
                diagnosis='Document archive'
            )
        
        # Create archive
        archive = DocumentArchive.objects.create(
            patient=patient,
            archive_name=archive_name,
            description=description,
            created_by=request.user
        )
        
        # Log activity
        from hospital.models import ActivityLog
        ActivityLog.objects.create(
            user=request.user,
            action='CREATE',
            model_name='DocumentArchive',
            object_id=archive.id,
            description=f'Created document archive: {archive_name} for {patient.name}',
            ip_address=get_client_ip(request)
        )
        
        return JsonResponse({
            "success": True,
            "message": "Document archive created successfully",
            "archive_id": archive.id
        })
        
    except Patient.DoesNotExist:
        return JsonResponse({"error": "Patient not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@csrf_exempt
def generate_discharge_summary(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed"}, status=405)
    
    try:
        from hospital.models import UserRole, Document
        user_role = UserRole.objects.get(user=request.user).role
    except UserRole.DoesNotExist:
        user_role = 'PATIENT'
    
    # Check permissions
    if user_role not in ['ADMIN', 'DOCTOR']:
        return JsonResponse({"error": "Access denied. Only doctors and admins can generate discharge summaries."}, status=403)
    
    try:
        data = json.loads(request.body)
        patient_name = data['patient_name']
        
        # Get or create patient by name
        try:
            patient = Patient.objects.get(name__iexact=patient_name)
        except Patient.DoesNotExist:
            # Create new patient if not exists
            patient = Patient.objects.create(
                name=patient_name,
                age=30,
                gender='Other',
                phone='0000000000',
                email=f'{patient_name.lower().replace(" ", ".")}@hospital.com',
                address='Address to be updated',
                diagnosis='Discharge summary'
            )
        
        # Get patient's appointments
        appointments = Appointment.objects.filter(patient=patient, status='COMPLETED').order_by('-date')
        
        # Get patient's pharmacy records
        pharmacy_records = Pharmacy.objects.filter(patient=patient).order_by('-date_issued')
        
        # Get patient's billing records
        billing_records = Billing.objects.filter(patient=patient).order_by('-billing_date')
        
        # Generate discharge summary content
        summary_content = f"""
DISCHARGE SUMMARY

Patient Information:
- Name: {patient.name}
- Age: {patient.age}
- Gender: {patient.gender}
- Phone: {patient.phone}
- Email: {patient.email}
- Address: {patient.address}

Diagnosis: {patient.diagnosis}

Treatment Summary:
Total Appointments: {appointments.count()}
Prescribed Medicines: {pharmacy_records.count()}
Total Billing Amount: ${sum(record.total_amount for record in billing_records):.2f}

Recent Appointments:
"""
        
        for apt in appointments[:5]:  # Last 5 appointments
            summary_content += f"""
- Date: {apt.date.strftime('%Y-%m-%d %H:%M')}
  Doctor: {apt.doctor.name}
  Reason: {apt.reason}
  Notes: {apt.notes or 'N/A'}
"""
        
        summary_content += """
Medications Prescribed:
"""
        
        for med in pharmacy_records[:10]:  # Last 10 medications
            summary_content += f"""
- {med.medicine_name} ({med.dosage})
  Quantity: {med.quantity}
  Prescribed by: Dr. {med.prescribed_by.name}
  Date: {med.date_issued.strftime('%Y-%m-%d')}
"""
        
        summary_content += f"""
Billing Summary:
"""
        
        for bill in billing_records[:5]:  # Last 5 billing records
            summary_content += f"""
- Date: {bill.billing_date.strftime('%Y-%m-%d')}
  Amount: ${bill.total_amount:.2f}
  Status: {bill.status}
  Payment Method: {bill.payment_method or 'N/A'}
"""
        
        summary_content += f"""
Generated on: {timezone.now().strftime('%Y-%m-%d %H:%M:%S')}
Generated by: {request.user.username}
Hospital Management System
"""
        
        # Create document record for discharge summary
        document = Document.objects.create(
            patient=patient,
            title=f"Discharge Summary - {timezone.now().strftime('%Y-%m-%d')}",
            document_type='DISCHARGE_SUMMARY',
            description=f"Automatically generated discharge summary for {patient.name}",
            uploaded_by=request.user,
            is_confidential=True
        )
        
        # Save summary as PDF file (simplified - in production, use proper PDF generation)
        import os
        from django.conf import settings
        
        # Create documents directory if it doesn't exist
        docs_dir = os.path.join(settings.MEDIA_ROOT, 'documents', timezone.now().strftime('%Y'), timezone.now().strftime('%m'))
        os.makedirs(docs_dir, exist_ok=True)
        
        # Save as text file (in production, use PDF library)
        filename = f"discharge_summary_{patient.id}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.txt"
        filepath = os.path.join(docs_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(summary_content)
        
        # Update document file path
        document.file.name = f"documents/{timezone.now().strftime('%Y')}/{timezone.now().strftime('%m')}/{filename}"
        document.save()
        
        # Log activity
        from hospital.models import ActivityLog
        ActivityLog.objects.create(
            user=request.user,
            action='CREATE',
            model_name='Document',
            object_id=document.id,
            description=f'Generated discharge summary for {patient.name}',
            ip_address=get_client_ip(request)
        )
        
        return JsonResponse({
            "success": True,
            "message": "Discharge summary generated successfully",
            "document_id": document.id,
            "download_url": f"/download-document/{document.id}/"
        })
        
    except Patient.DoesNotExist:
        return JsonResponse({"error": "Patient not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip

def get_patients(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    # Check user role
    try:
        from hospital.models import UserRole
        user_role = UserRole.objects.get(user=request.user).role
    except UserRole.DoesNotExist:
        user_role = 'PATIENT'  # Default role
    
    # Only ADMIN, DOCTOR, NURSE, RECEPTIONIST can view patients
    if user_role not in ['ADMIN', 'DOCTOR', 'NURSE', 'RECEPTIONIST']:
        return JsonResponse({"error": "Access denied. Insufficient permissions."}, status=403)
    
    patients = Patient.objects.all()
    data = []
    for p in patients:
        data.append({
            "id": p.id,
            "name": p.name,
            "age": p.age,
            "gender": p.gender,
            "phone": p.phone,
            "email": p.email,
            "address": p.address,
            "diagnosis": p.diagnosis,
            "created_at": p.created_at.strftime("%Y-%m-%d %H:%M")
        })
    return JsonResponse(data, safe=False)

def get_doctors(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    doctors = Doctor.objects.all()
    data = []
    for d in doctors:
        data.append({
            "id": d.id,
            "name": d.name,
            "specialization": d.specialization,
            "phone": d.phone,
            "email": d.email,
            "qualification": d.qualification,
            "experience_years": d.experience_years,
            "available_days": d.available_days
        })
    return JsonResponse(data, safe=False)

@csrf_exempt
@require_http_methods(["POST"])
def create_appointment(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    try:
        data = json.loads(request.body)
        
        # Validate required fields
        if not data.get('name') or not data.get('doctor_name') or not data.get('date'):
            return JsonResponse({"error": "Appointment name, doctor name, and date are required"}, status=400)
        
        # Get or create specific patient (Nikitha)
        try:
            patient = Patient.objects.get(name="Nikitha")
            if not patient:
                patient = Patient.objects.create(
                    name="Nikitha",
                    diagnosis="General",
                    age=28,
                    gender="F",
                    phone="9876543211"
                )
        except Patient.DoesNotExist:
            return JsonResponse({"error": "Patient Nikitha not found"}, status=404)
        except Exception as e:
            return JsonResponse({"error": f"Database error: {str(e)}"}, status=500)
        
        # Create or get specific doctor (Sushmitha)
        doctor_name = data['doctor_name']
        doctor, created = Doctor.objects.get_or_create(
            name=doctor_name,
            defaults={
                'specialization': 'General',
                'phone': '8888888884',
                'email': f'{doctor_name.lower().replace(" ", ".")}@hospital.com',
                'qualification': 'MBBS',
                'experience_years': 8,
                'available_days': 'Mon-Thu'
            }
        )
        
        # Parse date
        from datetime import datetime
        appointment_date = datetime.fromisoformat(data['date'].replace('Z', '+00:00'))
        
        # Get symptoms list
        symptoms = data.get('symptoms', [])
        symptoms_text = ', '.join(symptoms) if symptoms else 'None'
        
        # Create appointment notes with all details
        notes = f"Type: {data.get('appointment_type', 'Regular')}\n"
        notes += f"Symptoms: {symptoms_text}\n"
        if data.get('additional_notes'):
            notes += f"Additional Notes: {data['additional_notes']}"
        
        appointment = Appointment.objects.create(
            patient=patient,
            doctor=doctor,
            date=appointment_date,
            reason=data['name'],
            notes=notes,
            status='SCHEDULED'
        )
        
        return JsonResponse({
            "success": True,
            "message": "Appointment created successfully",
            "appointment": {
                "id": appointment.id,
                "patient": appointment.patient.name,
                "doctor": appointment.doctor.name,
                "date": appointment.date.strftime("%Y-%m-%d %H:%M"),
                "reason": appointment.reason,
                "status": appointment.status,
                "notes": appointment.notes,
                "appointment_type": data.get('appointment_type', 'Regular'),
                "symptoms": symptoms,
                "additional_notes": data.get('additional_notes', '')
            }
        })
        
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

def get_appointments(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    appointments = Appointment.objects.all()
    data = []
    for a in appointments:
        # Parse notes to extract structured data if available
        appointment_type = 'Regular'
        symptoms = []
        additional_notes = ''
        
        if a.notes:
            lines = a.notes.split('\n')
            for line in lines:
                if line.startswith('Type:'):
                    appointment_type = line.replace('Type:', '').strip()
                elif line.startswith('Symptoms:'):
                    symptoms_str = line.replace('Symptoms:', '').strip()
                    symptoms = symptoms_str.split(', ') if symptoms_str and symptoms_str != 'None' else []
                elif line.startswith('Additional Notes:'):
                    additional_notes = line.replace('Additional Notes:', '').strip()
        
        data.append({
            "id": a.id,
            "patient": a.patient.name,
            "doctor": a.doctor.name,
            "date": a.date.strftime("%Y-%m-%d %H:%M"),
            "reason": a.reason,
            "status": a.status,
            "notes": a.notes,
            "appointment_type": appointment_type,
            "symptoms": symptoms,
            "additional_notes": additional_notes
        })
    return JsonResponse(data, safe=False)

def get_billing(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    billing = Billing.objects.all()
    data = []
    for b in billing:
        data.append({
            "id": b.id,
            "patient": b.patient.name,
            "amount": str(b.amount),
            "description": b.description,
            "billing_date": b.billing_date.strftime("%Y-%m-%d %H:%M"),
            "status": b.status
        })
    return JsonResponse(data, safe=False)

@csrf_exempt
@require_http_methods(["POST"])
def create_pharmacy(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    try:
        data = json.loads(request.body)
        
        # Validate required fields
        required_fields = ['patient_name', 'patient_age', 'patient_gender', 'patient_phone', 'patient_address', 
                       'medicine_name', 'dosage', 'quantity', 'price_per_unit', 'prescribed_by']
        if not all([data.get(field) for field in required_fields]):
            return JsonResponse({"error": "Missing required fields"}, status=400)
        
        # Get or create patient with details
        patient_name = data['patient_name']
        patient_age = data['patient_age']
        patient_gender = data['patient_gender']
        patient_phone = data['patient_phone']
        patient_address = data['patient_address']
        medicine_name = data['medicine_name']
        dosage = data['dosage']
        quantity = data['quantity']
        price_per_unit = data['price_per_unit']
        prescribed_by_name = data['prescribed_by']
        
        try:
            patient = Patient.objects.get(name__iexact=patient_name)
            # Update existing patient with new details
            patient.age = patient_age
            patient.gender = patient_gender
            patient.phone = patient_phone
            patient.address = patient_address
            patient.email = f'{patient_name.lower().replace(" ", ".")}@hospital.com'
            patient.save()
        except Patient.DoesNotExist:
            # Create new patient with details
            patient = Patient.objects.create(
                name=patient_name,
                age=patient_age,
                gender=patient_gender,
                phone=patient_phone,
                email=f'{patient_name.lower().replace(" ", ".")}@hospital.com',
                address=patient_address,
                diagnosis='Medicine order'
            )
        
        # Get or create doctor
        try:
            doctor = Doctor.objects.get(name__iexact=prescribed_by_name)
        except Doctor.DoesNotExist:
            # Create new doctor if not exists
            doctor = Doctor.objects.create(
                name=prescribed_by_name,
                specialization='General',
                phone='8888888884',
                email=f'{prescribed_by_name.lower().replace(" ", ".")}@hospital.com',
                qualification='MBBS',
                experience_years=5,
                available_days='Mon-Fri'
            )
        
        # Create pharmacy record with all provided values
        from django.utils import timezone
        total_price = quantity * price_per_unit
        pharmacy = Pharmacy.objects.create(
            patient=patient,
            medicine_name=medicine_name,
            dosage=dosage,
            quantity=quantity,
            price_per_unit=price_per_unit,
            total_price=total_price,
            prescribed_by=doctor,
            date_issued=timezone.now()
        )
        
        return JsonResponse({
            "success": True,
            "message": "Medicine order placed successfully",
            "pharmacy_id": pharmacy.id
        })
        
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

def get_pharmacy(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    
    pharmacy = Pharmacy.objects.all()
    data = []
    for p in pharmacy:
        data.append({
            "id": p.id,
            "patient": p.patient.name,
            "medicine_name": p.medicine_name,
            "dosage": p.dosage,
            "quantity": p.quantity,
            "price_per_unit": str(p.price_per_unit),
            "total_price": str(p.total_price),
            "prescribed_by": p.prescribed_by.name,
            "date_issued": p.date_issued.strftime("%Y-%m-%d %H:%M")
        })
    return JsonResponse(data, safe=False)

urlpatterns = [
    path('', home),
    path('login/', login_view),
    path('logout/', logout_view),
    path('patients/', get_patients),
    path('doctors/', get_doctors),
    path('appointments/', get_appointments),
    path('appointments/create/', create_appointment),
    path('billing/', get_billing),
    path('pharmacy/', get_pharmacy),
    path('pharmacy/create/', create_pharmacy),
    path('documents/', get_documents),
    path('documents/upload/', upload_document),
    path('download-document/<int:document_id>/', download_document),
    path('documents/delete/', delete_document),
    path('document-archives/', get_document_archives),
    path('document-archives/create/', create_document_archive),
    path('generate-discharge-summary/', generate_discharge_summary),
]
