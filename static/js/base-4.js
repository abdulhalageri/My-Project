
    document.addEventListener('DOMContentLoaded', function () {
        const menuButton = document.getElementById('mobileMenuButton');
        const mobileMenu = document.getElementById('mobileMenu');

        if (menuButton && mobileMenu) {
            menuButton.addEventListener('click', function () {
                const isHidden = mobileMenu.classList.toggle('hidden');

                menuButton.setAttribute('aria-expanded', String(!isHidden));
                menuButton.setAttribute(
                    'aria-label',
                    isHidden ? 'Open navigation menu' : 'Close navigation menu'
                );
            });
        }
    });
    