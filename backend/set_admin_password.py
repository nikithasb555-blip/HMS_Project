import os
import sys
import django

# Set up Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hms.settings')
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

django.setup()

from django.contrib.auth.models import User

def set_admin_password():
    try:
        # Get admin user
        admin_user = User.objects.get(username='admin')
        
        # Set password
        admin_user.set_password('password123')
        admin_user.save()
        
        print("Admin password set successfully!")
        print("Username: admin")
        print("Password: password123")
        
    except User.DoesNotExist:
        print("Admin user not found!")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == '__main__':
    set_admin_password()
