"""
Instagram Account Creator - Modified and Updated By Tanmay
Author: @TanmayReturns
"""

import os
import random
import string
import time
import logging
import itertools
from typing import Optional, Dict, Tuple, Any, List
from dataclasses import dataclass
from enum import Enum

import names
from curl_cffi import requests as curl_requests

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ResponseStatus(Enum):
    """Enum for response status types"""
    SUCCESS = "ok"
    FAILURE = "fail"
    ACCOUNT_CREATED = "account_created"
    EMAIL_SENT = "email_sent"


@dataclass
class AccountCredentials:
    """Data class for storing account credentials"""
    username: str
    password: str
    email: str
    session_id: str
    csrf_token: str
    ds_user_id: str
    ig_did: str
    rur: str
    mid: str
    datr: str

    def get_cookie_string(self) -> str:
        """Returns the formatted cookie string requested for headers"""
        return (
            f"datr={self.datr}; ig_did={self.ig_did}; mid={self.mid}; "
            f"wd=360x627; csrftoken={self.csrf_token}; ds_user_id={self.ds_user_id}; "
            f"sessionid={self.session_id}; rur=\"{self.rur}\""
        )

    def __str__(self) -> str:
        return (
            f"Email: {self.email}\n"
            f"Username: {self.username}\n"
            f"Password: {self.password}\n"
            f"Cookie String:\n{self.get_cookie_string()}"
        )


def get_dot_combinations(email: str, max_count: int) -> List[str]:
    """
    Generate Gmail dot trick combinations.
    Example: test@gmail.com -> t.est@gmail.com, te.st@gmail.com, etc.
    """
    try:
        username, domain = email.split('@')
    except ValueError:
        logger.error("Invalid email format.")
        return [email]

    if "gmail.com" not in domain.lower():
        logger.warning("Dot trick works best with @gmail.com addresses.")

    # Remove existing dots to get the base
    username = username.replace('.', '')
    
    combinations = []
    # Calculate possible insertion points (between characters)
    positions = range(1, len(username))
    
    # 1 << len(positions) gives 2^(length-1) total combinations
    total_combinations = 1 << len(positions)
    
    for i in range(total_combinations):
        if len(combinations) >= max_count:
            break
            
        parts = []
        last_pos = 0
        for j, pos in enumerate(positions):
            if (i >> j) & 1:
                parts.append(username[last_pos:pos])
                last_pos = pos
        parts.append(username[last_pos:])
        combinations.append('.'.join(parts) + '@' + domain)
        
    return combinations


class InstagramAccountCreator:
    BASE_URL = "https://www.instagram.com"
    API_BASE_URL = f"{BASE_URL}/api/v1"

    def __init__(self, country: str = "US", language: str = "en", proxies: Optional[Dict] = None):
        self.country = country
        self.language = language
        self.proxies = proxies

        # Initialize session with Chrome impersonation to bypass basic TLS fingerprinting
        self.session = curl_requests.Session()
        self.session.impersonate = 'chrome110'

        self.headers = None
        self.user_agent = None

    def _generate_user_agent(self) -> str:
        android_version = random.randint(9, 13)
        device_code = ''.join(random.choices(string.ascii_uppercase, k=3))
        device_number = random.randint(111, 999)

        return (
            f'Mozilla/5.0 (Linux; Android {android_version}; {device_code}{device_number}) '
            f'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/111.0.0.0 Mobile Safari/537.36'
        )

    def _extract_value_from_html(self, html: str, start_marker: str, end_marker: str) -> Optional[str]:
        try:
            start_index = html.index(start_marker) + len(start_marker)
            end_index = html.index(end_marker, start_index)
            return html[start_index:end_index]
        except (ValueError, IndexError):
            return None

    def generate_headers(self) -> Dict[str, str]:
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                self.user_agent = self._generate_user_agent()

                initial_response = self.session.get(
                    self.BASE_URL,
                    headers={'user-agent': self.user_agent},
                    proxies=self.proxies,
                    timeout=30
                )

                js_datr = initial_response.cookies.get('datr')
                csrf_token = initial_response.cookies.get('csrftoken')
                ig_did = initial_response.cookies.get('ig_did')
                mid = self._extract_value_from_html(initial_response.text, '{"mid":{"value":"', '",')

                if not all([js_datr, csrf_token, ig_did, mid]):
                    raise ValueError("Failed to extract required values from initial response")

                headers_step1 = {
                    'authority': 'www.instagram.com',
                    'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
                    'accept-language': f'{self.language}-{self.country},en-US;q=0.8,en;q=0.7',
                    'cookie': f'dpr=3; csrftoken={csrf_token}; mid={mid}; ig_nrcb=1; ig_did={ig_did}; datr={js_datr}',
                    'sec-ch-ua-platform': '"Android"',
                    'upgrade-insecure-requests': '1',
                    'user-agent': self.user_agent,
                }

                secondary_response = self.session.get(
                    self.BASE_URL,
                    headers=headers_step1,
                    proxies=self.proxies,
                    timeout=30
                )

                app_id = self._extract_value_from_html(secondary_response.text, 'APP_ID":"', '"')
                rollout_hash = self._extract_value_from_html(secondary_response.text, 'rollout_hash":"', '"')

                if not all([app_id, rollout_hash]):
                    raise ValueError("Failed to extract app ID or rollout hash")

                self.headers = {
                    'authority': 'www.instagram.com',
                    'accept': '*/*',
                    'accept-language': f'{self.language}-{self.country},en-US;q=0.8,en;q=0.7',
                    'content-type': 'application/x-www-form-urlencoded',
                    'cookie': f'dpr=3; csrftoken={csrf_token}; mid={mid}; ig_nrcb=1; ig_did={ig_did}; datr={js_datr}',
                    'origin': self.BASE_URL,
                    'referer': f'{self.BASE_URL}/accounts/signup/email/',
                    'user-agent': self.user_agent,
                    'x-asbd-id': '198387',
                    'x-csrftoken': csrf_token,
                    'x-ig-app-id': app_id,
                    'x-instagram-ajax': rollout_hash,
                    'x-requested-with': 'XMLHttpRequest',
                    'x-web-device-id': ig_did,
                }
                return self.headers

            except Exception as e:
                logger.error(f"Error generating headers (Attempt {attempt + 1}): {e}")
                if attempt == max_attempts - 1:
                    raise Exception(f"Failed to generate headers after {max_attempts} attempts") from e
                time.sleep(2)

    def _generate_custom_username(self, email: str) -> str:
        """
        Generates a username locally to avoid API rate limits.
        Rule: emailfirst5 + 3randomalphanumeric
        """
        # Get base email and remove any dots inside it
        base_name = email.split('@')[0].replace('.', '')
        # Get first 5 characters
        first_5 = base_name[:5]
        # Generate 3 random alphanumeric characters
        suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=3))
        return f"{first_5}{suffix}"

    def send_verification_email(self, email: str) -> bool:
        if not self.headers:
            raise ValueError("Headers not generated. Call generate_headers() first.")

        try:
            device_id = self.headers['cookie'].split('mid=')[1].split(';')[0]
            data = {'device_id': device_id, 'email': email}

            response = self.session.post(
                f'{self.API_BASE_URL}/accounts/send_verify_email/',
                headers=self.headers,
                data=data,
                proxies=self.proxies,
                timeout=30
            )

            if f'"{ResponseStatus.EMAIL_SENT.value}":true' in response.text:
                logger.info(f"Verification email sent successfully to {email}")
                return True
            else:
                logger.error(f"Failed to send verification email: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Error sending verification email: {e}")
            return False

    def validate_verification_code(self, email: str, code: str) -> Optional[str]:
        if not self.headers:
            raise ValueError("Headers not generated.")

        try:
            headers = self.headers.copy()
            headers['referer'] = f'{self.BASE_URL}/accounts/signup/emailConfirmation/'
            device_id = self.headers['cookie'].split('mid=')[1].split(';')[0]

            data = {'code': code, 'device_id': device_id, 'email': email}

            response = self.session.post(
                f'{self.API_BASE_URL}/accounts/check_confirmation_code/',
                headers=headers,
                data=data,
                proxies=self.proxies,
                timeout=30
            )

            response_json = response.json()
            if response_json.get('status') == ResponseStatus.SUCCESS.value:
                return response_json.get('signup_code')
            else:
                logger.error(f"Failed to validate code: {response.text}")

        except Exception as e:
            logger.error(f"Error validating verification code: {e}")

        return None

    def create_account(self, email: str, signup_code: str, username: str) -> Optional[AccountCredentials]:
        if not self.headers:
            raise ValueError("Headers not generated.")

        try:
            first_name = names.get_first_name()
            password = f"{first_name.strip()}@{random.randint(111, 999)}"
            month, day, year = random.randint(1, 12), random.randint(1, 28), random.randint(1990, 2001)

            headers = self.headers.copy()
            headers['referer'] = f'{self.BASE_URL}/accounts/signup/username/'

            data = {
                'enc_password': f'#PWD_INSTAGRAM_BROWSER:0:{int(time.time())}:{password}',
                'email': email,
                'username': username,
                'first_name': first_name,
                'month': month,
                'day': day,
                'year': year,
                'client_id': self.headers['cookie'].split('mid=')[1].split(';')[0],
                'seamless_login_enabled': '1',
                'tos_version': 'row',
                'force_sign_up_code': signup_code,
            }

            logger.info(f"Creating account with username: {username}")

            response = self.session.post(
                f'{self.API_BASE_URL}/web/accounts/web_create_ajax/',
                headers=headers,
                data=data,
                proxies=self.proxies,
                timeout=30
            )

            if f'"{ResponseStatus.ACCOUNT_CREATED.value}":true' in response.text:
                credentials = AccountCredentials(
                    username=username,
                    password=password,
                    email=email,
                    session_id=response.cookies.get('sessionid', ''),
                    csrf_token=response.cookies.get('csrftoken', ''),
                    ds_user_id=response.cookies.get('ds_user_id', ''),
                    ig_did=response.cookies.get('ig_did', ''),
                    rur=response.cookies.get('rur', ''),
                    mid=self.headers['cookie'].split('mid=')[1].split(';')[0],
                    datr=self.headers['cookie'].split('datr=')[1].split(';')[0] if 'datr=' in self.headers['cookie'] else ''
                )
                return credentials
            else:
                logger.error(f"Account creation failed: {response.text}")

        except Exception as e:
            logger.error(f"Error creating account: {e}")

        return None

    def run_account_creation_flow(self, email: str) -> Optional[AccountCredentials]:
        try:
            # Generate username locally to bypass the Instagram suggestion rate-limit
            username = self._generate_custom_username(email)
            
            logger.info("Generating headers...")
            self.generate_headers()

            logger.info(f"Sending verification email to {email}...")
            if not self.send_verification_email(email):
                return None

            code = input(f"Enter the OTP sent to {email}: ").strip()

            logger.info("Validating code...")
            signup_code = self.validate_verification_code(email, code)

            if not signup_code:
                return None

            logger.info("Submitting account creation payload...")
            credentials = self.create_account(email, signup_code, username)

            return credentials

        except Exception as e:
            logger.error(f"Error in account creation flow: {e}")
            return None


def main():
    print("=" * 60)
    print("Instagram Account Creator (Bulk & Dot Trick Edition)")
    print("Tool Made By @CoderNamaste")
    print("=" * 60)

    creator = InstagramAccountCreator(country='US', language='en')

    base_email = input("\nEnter your base Gmail address: ").strip()
    if not base_email:
        print("Email address is required!")
        return

    try:
        count = int(input("How many accounts do you want to create? (e.g. 10): ").strip())
    except ValueError:
        print("Please enter a valid number.")
        return

    # Generate the requested number of dotted email combinations
    target_emails = get_dot_combinations(base_email, count)
    
    print(f"\n[+] Generated {len(target_emails)} email variations.")
    
    successful_accounts = []

    for i, target_email in enumerate(target_emails, 1):
        print("\n" + "=" * 60)
        print(f"--- Creating Account {i}/{len(target_emails)} | Target: {target_email} ---")
        print("=" * 60)
        
        credentials = creator.run_account_creation_flow(target_email)

        if credentials:
            print("\n[SUCCESS] Account Created!")
            print(credentials)
            successful_accounts.append(credentials)
            
            # Auto-save format
            with open("accounts.txt", "a") as f:
                f.write(f"{credentials.username}:{credentials.password} | {credentials.get_cookie_string()}\n")
            print(f"[+] Saved {credentials.username} to accounts.txt")
        else:
            print("\n[FAILED] Failed to create account for this email.")

        if i < len(target_emails):
            print("\nWaiting 3 seconds before next request to avoid IP flags...")
            time.sleep(3)
            
    print("\n" + "=" * 60)
    print(f"FINISHED! Successfully created {len(successful_accounts)} out of {len(target_emails)} accounts.")
    print("=" * 60)


if __name__ == "__main__":
    main()