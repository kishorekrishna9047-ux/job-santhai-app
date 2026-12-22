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
                .sorted(Comparator.comparingInt(SuggestedJobDto::getMatchScore).reversed()
                        .thenComparing(SuggestedJobDto::getId))
                .limit(5)
                .toList();
    }

    public int calculateScore(Job job, CandidateProfile profile) {
        int skillsScore = scoreSkills(profile.getSkills(), job.getRequiredSkills());
        int roleScore = scoreRole(profile.getRole(), job.getTitle(), job.getRoleKeywords());
        int locationScore = scoreLocation(profile.getCity(), job.getCity());
        int shiftScore = scoreShift(profile.getShift(), job.getShift());
        int salaryScore = scoreSalary(profile.getExpectedSalary(), job.getSalaryMin(), job.getSalaryMax());
        return skillsScore + roleScore + locationScore + shiftScore + salaryScore;
    }

    private int scoreSkills(String candidateSkills, String jobSkills) {
        if (isBlank(candidateSkills) || isBlank(jobSkills)) return 0;
        Set<String> candTokens = tokenize(candidateSkills);
        Set<String> jobTokens = tokenize(jobSkills);
        if (jobTokens.isEmpty()) return 0;

        long matches = jobTokens.stream()
                .filter(jt -> candTokens.stream().anyMatch(ct -> ct.contains(jt) || jt.contains(ct)))
                .count();
        return (int) Math.min(30, Math.round((matches * 30.0) / jobTokens.size()));
    }

    private int scoreRole(String candidateRole, String jobTitle, String roleKeywords) {
        if (isBlank(candidateRole)) return 0;
        Set<String> candTokens = tokenize(candidateRole);
        String combined = ((jobTitle == null ? "" : jobTitle) + " " + (roleKeywords == null ? "" : roleKeywords)).toLowerCase();

        long matches = candTokens.stream().filter(combined::contains).count();
        if (matches == 0) return 0;
        return (int) Math.min(20, Math.round((matches * 20.0) / candTokens.size()));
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

    private int scoreShift(String candidateShift, String jobShift) {
        if (isBlank(candidateShift) || isBlank(jobShift)) return 0;
        String c = candidateShift.trim().toLowerCase();
        String j = jobShift.trim().toLowerCase();
        if (c.equals(j) || c.contains(j) || j.contains(c)) {
            return 15;
        }
        return 0;
    }

    private int scoreSalary(Integer expectedSalary, Integer salaryMin, Integer salaryMax) {
        if (expectedSalary == null || salaryMax == null) return 0;
        if (expectedSalary <= salaryMax) {
            return 15;
        }
        if (expectedSalary <= salaryMax * 1.2) {
            return 8;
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
        dto.setMatchScore(calculateScore(job, profile));
        dto.setAlreadyApplied(alreadyApplied);
        return dto;
    }

    private boolean isBlank(String s) {
        return s == null || s.isBlank();
    }
}
