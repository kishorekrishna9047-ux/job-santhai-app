package com.jobsanthai.service;

import com.jobsanthai.dto.SuggestedJobDto;
import com.jobsanthai.entity.Application;
import com.jobsanthai.entity.CandidateProfile;
import com.jobsanthai.entity.Job;
import com.jobsanthai.entity.User;
import com.jobsanthai.repository.ApplicationRepository;
import com.jobsanthai.repository.CandidateProfileRepository;
import com.jobsanthai.repository.JobRepository;
import com.jobsanthai.repository.UserRepository;
import org.springframework.stereotype.Service;

import java.util.*;
import java.util.stream.Collectors;

@Service
public class JobMatchingService {

    private final UserRepository userRepository;
    private final CandidateProfileRepository profileRepository;
    private final JobRepository jobRepository;
    private final ApplicationRepository applicationRepository;

    public JobMatchingService(
            UserRepository userRepository,
            CandidateProfileRepository profileRepository,
            JobRepository jobRepository,
            ApplicationRepository applicationRepository) {
        this.userRepository = userRepository;
        this.profileRepository = profileRepository;
        this.jobRepository = jobRepository;
        this.applicationRepository = applicationRepository;
    }

    public List<SuggestedJobDto> getTopSuggestedJobs(String userEmail) {
        User user = userRepository.findByEmail(userEmail.toLowerCase())
                .orElseThrow(() -> new IllegalArgumentException("User not found"));

        CandidateProfile profile = profileRepository.findByUserId(user.getId())
                .orElse(new CandidateProfile());

        Set<Long> appliedJobIds = applicationRepository.findByUserId(user.getId()).stream()
                .map(app -> app.getJob().getId())
                .collect(Collectors.toSet());

        return jobRepository.findAll().stream()
                .map(job -> toSuggestedDto(job, profile, appliedJobIds.contains(job.getId())))
                .filter(dto -> isRelevantMatch(dto, profile))
                .sorted(Comparator.comparingInt(SuggestedJobDto::getMatchScore).reversed()
                        .thenComparing(SuggestedJobDto::getId))
                .limit(5)
                .toList();
    }

    public int calculateScore(Job job, CandidateProfile profile) {
        int roleScore = scoreRole(profile.getRole(), job.getTitle(), job.getRoleKeywords(), job.getDescription());
        int skillsScore = scoreSkills(profile.getSkills(), job.getRequiredSkills());
        int locationScore = scoreLocation(profile.getCity(), job.getCity());
        int experienceScore = scoreExperience(profile.getExperience(), job.getMinExperience());
        int shiftScore = scoreShift(profile.getShift(), job.getShift(), job.getJobType());
        int salaryScore = scoreSalary(profile.getExpectedSalary(), job.getSalaryMin(), job.getSalaryMax());
        return roleScore + skillsScore + locationScore + experienceScore + shiftScore + salaryScore;
    }

    private boolean isRelevantMatch(SuggestedJobDto dto, CandidateProfile profile) {
        if (dto.getMatchScore() < 20) {
            return false;
        }
        boolean hasRoleOrSkillsOrCity = !isBlank(profile.getRole())
                || (!isBlank(profile.getSkills()) && !isSkippedValue(profile.getSkills()))
                || !isBlank(profile.getCity());
        if (!hasRoleOrSkillsOrCity) {
            return true;
        }
        return dto.getMatchReason() != null && !dto.getMatchReason().isBlank();
    }

    private int scoreSkills(String candidateSkills, String jobSkills) {
        if (isBlank(candidateSkills) || isSkippedValue(candidateSkills) || isBlank(jobSkills)) return 0;
        Set<String> candTokens = tokenize(candidateSkills);
        Set<String> jobTokens = tokenize(jobSkills);
        if (jobTokens.isEmpty() || candTokens.isEmpty()) return 0;

        long matches = jobTokens.stream()
                .filter(jt -> candTokens.stream().anyMatch(ct -> ct.contains(jt) || jt.contains(ct)))
                .count();
        return (int) Math.min(25, Math.round((matches * 25.0) / jobTokens.size()));
    }

    private int scoreRole(String candidateRole, String jobTitle, String roleKeywords, String description) {
        if (isBlank(candidateRole)) return 0;
        Set<String> candTokens = tokenize(candidateRole).stream()
                .filter(t -> !Set.of("job", "jobs", "work", "role", "position", "want", "need").contains(t))
                .collect(Collectors.toSet());
        if (candTokens.isEmpty()) return 0;

        String combined = ((jobTitle == null ? "" : jobTitle) + " "
                + (roleKeywords == null ? "" : roleKeywords) + " "
                + (description == null ? "" : description)).toLowerCase();

        long matches = candTokens.stream().filter(combined::contains).count();
        if (matches == 0) return 0;
        return (int) Math.min(30, Math.round((matches * 30.0) / candTokens.size()));
    }

    private int scoreLocation(String candidateCity, String jobCity) {
        if (isBlank(candidateCity) || isBlank(jobCity)) return 0;
        String c = candidateCity.trim().toLowerCase();
        String j = jobCity.trim().toLowerCase();
        if (c.equals(j) || c.contains(j) || j.contains(c)) {
            return 20;
        }
        return 0;
    }

    private int scoreExperience(String candidateExp, String jobMinExp) {
        if (isBlank(candidateExp) || isBlank(jobMinExp)) return 0;
        String c = candidateExp.trim().toLowerCase();
        String j = jobMinExp.trim().toLowerCase();
        if (c.contains("fresher") && (j.contains("fresher") || j.contains("0"))) {
            return 10;
        }
        if (c.equals(j) || j.contains(c) || c.contains(j)) {
            return 10;
        }
        if (!c.contains("fresher") && j.contains("fresher")) {
            return 8;
        }
        return 0;
    }

    private int scoreShift(String candidateShift, String jobShift, String jobType) {
        if (isBlank(candidateShift)) return 0;
        String c = candidateShift.trim().toLowerCase();
        String jShift = jobShift == null ? "" : jobShift.trim().toLowerCase();
        String jType = jobType == null ? "" : jobType.trim().toLowerCase();
        if ((!jShift.isEmpty() && (c.equals(jShift) || c.contains(jShift) || jShift.contains(c)))
                || (!jType.isEmpty() && (c.equals(jType) || c.contains(jType) || jType.contains(c)))) {
            return 10;
        }
        return 0;
    }

    private int scoreSalary(Integer expectedSalary, Integer salaryMin, Integer salaryMax) {
        if (expectedSalary == null || expectedSalary <= 0 || salaryMax == null) return 0;
        if (expectedSalary <= salaryMax) {
            return 5;
        }
        if (expectedSalary <= salaryMax * 1.2) {
            return 3;
        }
        return 0;
    }

    private Set<String> tokenize(String text) {
        return Arrays.stream(text.toLowerCase().split("[,;/\\s]+"))
                .map(String::trim)
                .filter(s -> s.length() >= 2)
                .collect(Collectors.toSet());
    }

    private SuggestedJobDto toSuggestedDto(Job job, CandidateProfile profile, boolean alreadyApplied) {
        SuggestedJobDto dto = new SuggestedJobDto();
        dto.setId(job.getId());
        dto.setTitle(job.getTitle());
        dto.setCompany(job.getCompany());
        dto.setCity(job.getCity());
        dto.setRequiredSkills(job.getRequiredSkills());
        dto.setMinExperience(job.getMinExperience());
        dto.setShift(job.getShift());
        dto.setSalaryMin(job.getSalaryMin());
        dto.setSalaryMax(job.getSalaryMax());
        dto.setJobType(job.getJobType());
        dto.setDescription(job.getDescription());

        int roleScore = scoreRole(profile.getRole(), job.getTitle(), job.getRoleKeywords(), job.getDescription());
        int skillsScore = scoreSkills(profile.getSkills(), job.getRequiredSkills());
        int locationScore = scoreLocation(profile.getCity(), job.getCity());
        int experienceScore = scoreExperience(profile.getExperience(), job.getMinExperience());
        int shiftScore = scoreShift(profile.getShift(), job.getShift(), job.getJobType());
        int salaryScore = scoreSalary(profile.getExpectedSalary(), job.getSalaryMin(), job.getSalaryMax());

        dto.setMatchScore(roleScore + skillsScore + locationScore + experienceScore + shiftScore + salaryScore);
        dto.setMatchReason(buildMatchReason(job, profile, roleScore, skillsScore, locationScore, experienceScore, shiftScore, salaryScore));
        dto.setAlreadyApplied(alreadyApplied);
        return dto;
    }

    private String buildMatchReason(
            Job job,
            CandidateProfile profile,
            int roleScore,
            int skillsScore,
            int locationScore,
            int experienceScore,
            int shiftScore,
            int salaryScore) {
        List<String> reasons = new ArrayList<>();
        if (roleScore > 0) reasons.add("role (" + profile.getRole() + ")");
        if (locationScore > 0) reasons.add("location (" + job.getCity() + ")");
        if (skillsScore > 0) reasons.add("skills (" + job.getRequiredSkills() + ")");
        if (experienceScore > 0) reasons.add("experience (" + job.getMinExperience() + ")");
        if (shiftScore > 0) reasons.add("job type (" + job.getShift() + ")");
        if (salaryScore > 0 && job.getSalaryMax() != null) {
            reasons.add("salary (up to ₹" + job.getSalaryMax() + ")");
        }
        if (reasons.isEmpty()) {
            return "";
        }
        return "Matches " + String.join(", ", reasons);
    }

    private boolean isSkippedValue(String s) {
        String lower = s.trim().toLowerCase();
        return lower.equals("any") || lower.equals("skipped");
    }

    private boolean isBlank(String s) {
        return s == null || s.isBlank();
    }
}
