
                        const timeElement = document.getElementById("timeTaken");
                        const totalSeconds = Math.max(0, Number(timeElement.dataset.seconds) || 0);
                        const minutes = Math.floor(totalSeconds / 60);
                        const seconds = totalSeconds % 60;

                            timeElement.textContent = minutes > 0
                            ? `${minutes}m ${seconds}s`
                            : `${seconds}s`;
                    