function togglePassword(inputId, button) {
    const input = document.getElementById(inputId);
    const icon = button.querySelector('iconify-icon');

    if (!input) return;

    const show = input.type === 'password';

    input.type = show ? 'text' : 'password';

    if (icon) {
        icon.setAttribute(
            'icon',
            show ? 'lucide:eye-off' : 'lucide:eye'
        );
    }

    button.setAttribute(
        'aria-label',
        show ? 'Hide password' : 'Show password'
    );
}

document.addEventListener('DOMContentLoaded', function () {
    const password = document.getElementById('id_password1');
    const confirmPassword = document.getElementById('id_password2');

    if (!password || !confirmPassword) return;

    const form = password.closest('form');
    if (!form) return;

    function validatePassword() {
        const value = password.value;

        const rules = {
            length: value.length >= 8,
            uppercase: /[A-Z]/.test(value),
            lowercase: /[a-z]/.test(value),
            number: /[0-9]/.test(value),
            special: /[!@#$%^&*(),.?":{}|<>]/.test(value)
        };

        const score = Object.values(rules).filter(Boolean).length;

        Object.entries(rules).forEach(([rule, valid]) => {
            const item = document.getElementById('rule-' + rule);

            if (item) {
                item.style.color = valid ? '#059669' : '#64748b';
                item.classList.toggle('is-valid', valid);
            }
        });

        const strengthBar = document.getElementById('password-strength-bar');
        const strengthText = document.getElementById('password-strength-text');

        let label = '';
        let color = '#e2e8f0';

        if (value) {
            if (score <= 2) {
                label = 'Weak';
                color = '#dc2626';
            } else if (score <= 4) {
                label = 'Medium';
                color = '#d97706';
            } else {
                label = 'Meets password requirements';
                color = '#059669';
            }
        }

        if (strengthBar) {
            strengthBar.style.width = (score * 20) + '%';
            strengthBar.style.backgroundColor = color;
        }

        if (strengthText) {
            strengthText.textContent = label;
            strengthText.style.color = color;
        }

        password.setCustomValidity(
            value && score !== 5
                ? 'Please meet all password requirements.'
                : ''
        );

        validateMatch();
    }

    function validateMatch() {
        const message = document.getElementById('password-match-text');
        const value = confirmPassword.value;
        const matches = value === password.value;

        confirmPassword.setCustomValidity(
            value && !matches ? 'Passwords do not match.' : ''
        );

        if (message) {
            message.textContent = !value
                ? ''
                : matches
                    ? 'Passwords match'
                    : 'Passwords do not match';

            message.style.color = matches ? '#059669' : '#dc2626';
        }
    }

    password.addEventListener('input', validatePassword);
    confirmPassword.addEventListener('input', validateMatch);

    let submitting = false;

    form.addEventListener('submit', function (event) {
        validatePassword();

        if (!form.checkValidity()) {
            event.preventDefault();
            form.reportValidity();
            return;
        }

        if (submitting) {
            event.preventDefault();
            return;
        }

        submitting = true;

        const button = form.querySelector('button[type="submit"]');

        if (button) {
            button.disabled = true;
            button.textContent = 'Creating your account...';
            button.style.opacity = '0.75';
            button.style.cursor = 'wait';
        }
    });

    validatePassword();
});