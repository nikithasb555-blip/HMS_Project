import os
import sys
import django

# Set up Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hms.settings')
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backend'))

django.setup()

from django.contrib.auth.models import User
from hospital.models import UserRole, Patient, Doctor

def setup_roles():
    """Setup user roles and test data"""
    try:
        # Set admin user role
        admin_user = User.objects.get(username='admin')
        admin_role, created = UserRole.objects.get_or_create(
            user=admin_user,
            defaults={'role': 'ADMIN'}
        )
        print(f"Admin role: {admin_role.role} (Created: {created})")
        
        # Create test users with different roles
        test_users = [
            ('doctor1', 'DOCTOR'),
            ('nurse1', 'NURSE'),
            ('receptionist1', 'RECEPTIONIST'),
            ('pharmacist1', 'PHARMACIST'),
            ('patient1', 'PATIENT'),
        ]
        
        for username, role in test_users:
            user, user_created = User.objects.get_or_create(
                username=username,
                defaults={'email': f'{username}@hospital.com'}
            )
            if user_created:
                user.set_password('password123')
                user.save()
                print(f"Created user: {username}")
            
            user_role, role_created = UserRole.objects.get_or_create(
                user=user,
                defaults={'role': role}
            )
            print(f"{username} role: {user_role.role} (Created: {role_created})")
        
        # Create some test data
        # Create test patients
        patient1, p_created = Patient.objects.get_or_create(
            name='John Doe',
            defaults={
                'age': 35,
                'gender': 'M',
                'phone': '1234567890',
                'email': 'john@example.com',
                'address': '123 Main St',
                'diagnosis': 'Hypertension'
            }
        )
        print(f"Patient John Doe: Created: {p_created}")
        
        # Create test doctors
        doctor1, d_created = Doctor.objects.get_or_create(
            name='Dr. Smith',
            defaults={
                'specialization': 'Cardiology',
                'phone': '0987654321',
                'email': 'smith@hospital.com',
                'qualification': 'MD',
                'experience_years': 10,
                'available_days': 'Mon-Fri'
            }
        )
        print(f"Dr. Smith: Created: {d_created}")
        
        print("\n✅ Roles and test data setup complete!")
        print("\nTest Users:")
        print("admin/password123 - ADMIN")
        print("doctor1/password123 - DOCTOR")
        print("nurse1/password123 - NURSE")
        print("receptionist1/password123 - RECEPTIONIST")
        print("pharmacist1/password123 - PHARMACIST")
        print("patient1/password123 - PATIENT")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == '__main__':
    setup_roles()
