# Candidate experiment only; base must match the sealed credential-free scratch
# probe imageID817846c2 before build. No accepted A-prime image/profile is changed.
FROM aprime-jenkins-probe:20261109
CMD ["serve", ":8080", "approved"]
