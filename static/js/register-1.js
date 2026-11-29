
                    function togglePassword(inputId, button) {
                        const input = document.getElementById(inputId);
                        const icon = button.querySelector('iconify-icon');
                        if (input.type === 'password') {
                            input.type = 'text';
                            icon.setAttribute('icon', 'lucide:eye-off');
                        } else {
                            input.type = 'password';
                            icon.setAttribute('icon', 'lucide:eye');
                        }
                    }
                